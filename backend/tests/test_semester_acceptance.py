"""A term from declared windows to a persisted real solver run, without university data."""
from app.api import runs
from app.models import Project, StudentGroup, TeacherCourse, TimeSlot
from app.models.auth import Role
from tests.test_roles_panel import _world, _user, _login


async def test_multi_role_semester(client, session, monkeypatch):
    program, _, course, _, project, teacher, _ = await _world(session)
    course.units = 2
    other = Project(name='other', term_id=project.term_id)
    group = StudentGroup(program_id=program.id, code='G', name='G', population=20, entry_year=1404)
    slots = [TimeSlot(day_of_week=d, ordinal=o, start_time=s, end_time=e) for d,o,s,e in
             [(0,3,'14:00','16:00'), (4,1,'10:00','12:00'), (4,2,'12:00','14:00')]]
    session.add_all([other, group, *slots, TeacherCourse(project_id=project.id, teacher_id=teacher.id, course_id=course.id)])
    await session.commit()
    for name, role, programs, tid in [('teacher', Role.TEACHER, [], teacher.id),
        ('head',Role.DEPARTMENT_HEAD,[program],None),('edu',Role.EDUCATION_ADMIN,[],None),('planner',Role.SCHEDULER,[],None)]:
        await _user(session,name,role,programs,tid)
    pid = project.id
    _login(client,'teacher')
    windows = [{'day_of_week':s.day_of_week,'start_ordinal':s.ordinal,'end_ordinal':s.ordinal} for s in slots[:2]]
    assert client.put(f'/api/teachers/{teacher.id}/availability?project_id={pid}', json=windows).status_code == 204
    assert client.get(f'/api/teachers/{teacher.id}/availability?project_id={other.id}').json() == []
    _login(client,'planner')
    assert client.post('/api/room-kinds',json={'code':'robotics','label':'رباتیک'}).status_code == 201
    _login(client,'head')
    offerings = f'/api/admin/terms/{pid}/offerings'
    assert client.put(offerings,json={'course_ids':[course.id]}).is_success
    assert client.put(f'{offerings}/{course.id}/room-kind',json={'required_room_type':'robotics'}).is_success
    assert client.put('/api/expert/cohort-courses',json={'project_id':pid,'program_id':program.id,'rows':[
        {'group_id':group.id,'teacher_id':teacher.id,'population':20,'course_id':course.id}]}).is_success
    _login(client,'edu')
    for code,kind,n in [('R','robotics',25),('A','normal',80)]:
        res = client.post('/api/classrooms',json={'code':code,'name':code,'type':kind,'capacity':n})
        assert res.status_code == 201, res.text
        if code=='R': room_id=res.json()['id']
    _login(client,'head')
    assert client.post('/api/expert/sections:generate',json={'project_id':pid}).status_code==403
    assert client.post('/api/expert/sections:generate',json={'project_id':pid,'program_id':program.id,'replace':True}).status_code==403
    assert client.post('/api/expert/sections:generate',json={'project_id':pid,'program_id':program.id}).json()=={'created':1}
    _login(client,'planner')
    assert client.put(f'/api/projects/{pid}/policy',json={'enabled_goals':['unassigned','teacher_gap']}).is_success
    monkeypatch.setattr(runs,'engine',session.bind)
    started=client.post('/api/runs',json={'project_id':pid,'workers':1})
    assert started.status_code==202,started.text
    run=started.json()['run_id']
    report=client.get(f'/api/runs/{run}/assignments').json()
    assert report['status']=='completed',report
    assert report['metrics']['room_fill_pct']==80
    assert report['metrics']['teacher_gap_hours']==0
    assert not report['unassigned'] and len(report['schedule'])==1
    row=report['schedule'][0]
    assert row['room_name']=='R' and (row['day'],row['ordinal']) in {(0,3),(4,1)}
    room_url=f'/api/terms/{pid}/rooms/{room_id}'
    assert client.put(room_url,json={'is_active':False}).is_success
    assert client.post('/api/runs',json={'project_id':pid}).status_code==409
    assert client.put(room_url,json={'is_active':True}).is_success
    assert client.get(f'/api/progress/{pid}').json()['ready']
    assert not client.get(f'/api/runs/by-project/{other.id}').json()
