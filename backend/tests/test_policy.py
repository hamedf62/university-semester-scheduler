import pytest

from tests.test_term_workflow import _term_and_project


@pytest.mark.parametrize('body', [
    {'enabled_goals': []}, {'enabled_goals': ['unassigned', 'bogus']},
    {'enabled_goals': ['unassigned', 'unassigned']}, {'enabled_goals': ['noon', 'unassigned']},
    {'max_sessions_per_day_per_section': 0}, {'max_sessions_per_day_per_section': 7},
    {'max_section_population': 0}, {'max_section_population': 501},
    {'max_general_section_population': 0}, {'max_general_section_population': 1001},
    {'ignore_capacity': True},
])
def test_invalid_policy_order_or_limit(scheduler_client, body):
    _, pid = _term_and_project(scheduler_client)
    assert scheduler_client.put(f'/api/projects/{pid}/policy', json=body).status_code == 422


def test_policy_isolation(scheduler_client):
    c = scheduler_client
    _, a = _term_and_project(c)
    _, b = _term_and_project(c, 'B')
    # پروژه A با ساخت B آرشیو شده و غیرقابل تغییر است؛ پس ابتدا A را فعال می‌کنیم
    assert c.put(f'/api/projects/{a}/policy', json={
        'enabled_goals': ['unassigned'], 'max_sessions_per_day_per_section': 2, 'minimize_room_waste': False
    }).status_code == 403
    assert c.post(f'/api/projects/{a}/activate').status_code == 200
    url = f'/api/projects/{a}/policy'
    response = c.get(url)
    assert response.status_code == 200
    defaults = response.json()
    assert defaults['available_goals'] == defaults['policy']['enabled_goals']
    assert defaults['hard_constraints']
    custom = {
        'enabled_goals': ['unassigned', 'teacher_gap'],
        'max_sessions_per_day_per_section': 2,
        'max_section_population': 45,
        'max_general_section_population': 100,
        'min_cohort_population': 10,
        'minimize_room_waste': False,
    }
    assert c.put(url, json=custom).is_success
    assert c.get(url).json()['policy'] == custom
    assert c.get(f'/api/projects/{b}/policy').json() == defaults
    assert c.get('/api/projects/999/policy').status_code == 404


def test_policy_permissions(education_client):
    url = '/api/projects/1/policy'
    assert education_client.get(url).status_code == 403
    assert education_client.put(url, json={}).status_code == 403


@pytest.fixture
async def ready_project(scheduler_client, session):
    from app.models import Section, TimeSlot
    from tests.test_term_workflow import _base

    c = scheduler_client
    _, pid = _term_and_project(c)
    data = _base(c)
    tid, cid = data['teacher']['id'], data['course']['id']
    assert c.put(f'/api/teachers/{tid}/availability?project_id={pid}', json=[
        {'day_of_week': 0, 'start_ordinal': 0, 'end_ordinal': 1}]).is_success
    assert c.put(f'/api/teachers/{tid}/courses?project_id={pid}', json=[cid]).is_success
    slots = [TimeSlot(day_of_week=0, ordinal=i, start_time=start, end_time=end)
             for i, (start, end) in enumerate([('08:00','10:00'), ('10:00','12:00')])]
    section = Section(project_id=pid, course_id=cid, teacher_id=tid, population=20, meetings_override=4)
    session.add_all([section, *slots])
    await session.commit()
    return pid, section.id, data['room']['id'], [s.id for s in slots]


async def test_forced_invalid_room(ready_project, scheduler_client, session, monkeypatch):
    from app.models import ClassroomUnavailability
    from app.api import runs

    pid, sid, rid, slots = ready_project
    session.add_all([ClassroomUnavailability(classroom_id=rid, timeslot_id=s) for s in slots])
    await session.commit()
    monkeypatch.setattr(runs, '_execute_run', lambda *args: None)
    res = scheduler_client.post('/api/runs', json={'project_id': pid, 'force': True})
    assert res.status_code == 409
    assert any(p['code'] == 'no_available_room_slot' and p['section_id'] == sid
               for p in res.json()['detail']['problems'])
    assert scheduler_client.get(f'/api/runs/by-project/{pid}').json() == []


@pytest.mark.parametrize('override', [None, ['unassigned']])
async def test_snapshot_drives_worker_and_report(override, ready_project, scheduler_client, session, monkeypatch):
    from app.api import runs

    c = scheduler_client
    pid, *_ = ready_project
    policy = {
        'enabled_goals': ['unassigned', 'teacher_gap'],
        'max_sessions_per_day_per_section': 2,
        'max_section_population': 45,
        'max_general_section_population': 100,
        'min_cohort_population': 10,
        'minimize_room_waste': False,
    }
    url = f'/api/projects/{pid}/policy'
    assert c.put(url, json=policy).is_success
    pending = []
    worker = runs._execute_run
    monkeypatch.setattr(runs, '_execute_run', lambda *args: pending.append(args))
    monkeypatch.setattr(runs, 'engine', session.bind)
    assert c.post('/api/runs', json={'project_id': pid, 'enabled_goals': ['noon']}).status_code == 422
    res = c.post('/api/runs', json={'project_id': pid, **({'enabled_goals': override} if override else {})})
    assert res.status_code == 202, res.text
    run_id = res.json()['run_id']
    assert c.put(url, json={}).is_success
    await worker(*pending[0])
    report = c.get(f'/api/runs/{run_id}/assignments').json()
    assert report['policy'] == {**policy, 'enabled_goals': override or policy['enabled_goals']}
    assert report['status'] == 'completed'
    assert report['metrics']['scheduled_sessions'] == 2
    assert report['metrics']['room_match_status'] == 'disabled'
    assert [g['name'] for g in c.get(f'/api/runs/{run_id}/goals').json()['goals']] == report['policy']['enabled_goals']


def test_precheck_uses_policy_daily_limit(ready_project, scheduler_client):
    pid, *_ = ready_project
    url = f'/api/projects/{pid}'
    assert 'too_few_days' in [p['code'] for p in scheduler_client.get(url+'/precheck').json()]
    assert scheduler_client.put(url+'/policy', json={'max_sessions_per_day_per_section': 2}).is_success
    assert 'too_few_days' not in [p['code'] for p in scheduler_client.get(url+'/precheck').json()]


async def test_worker_rechecks_room_closure(ready_project, scheduler_client, session, monkeypatch):
    from app.api import runs
    from app.models import ClassroomUnavailability
    pid, _, rid, slots = ready_project
    worker = runs._execute_run
    monkeypatch.setattr(runs, '_execute_run', lambda *args: None)
    monkeypatch.setattr(runs, 'engine', session.bind)
    res = scheduler_client.post('/api/runs', json={'project_id': pid})
    assert res.status_code == 202
    run_id = res.json()['run_id']
    session.add_all([ClassroomUnavailability(classroom_id=rid, timeslot_id=s) for s in slots])
    await session.commit()
    await worker(run_id)
    status = scheduler_client.get(f'/api/runs/{run_id}/status').json()
    assert (status['status'], status['stage']) == ('failed','validation')
