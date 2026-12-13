from sqlmodel import select
import pytest


async def test_import_writers_validate_before_replacing(session):
    from fastapi import HTTPException
    from app.models import Classroom, Course, RoomKind, Section
    from app.services.import_offerings import ParsedSection, ParsedSession, ParsedWorkbook, import_workbook

    kind = RoomKind(code='ceramics', label='سفال')
    session.add(kind)
    await session.commit()
    meeting = ParsedSession('درس', 0, '08:00', '10:00', 'both', 'R', 'R', 'R', kind.code)
    offering = ParsedSection('C', '01', 'C', 2, 0, 25, 20, '', 'نام استاد', 'گروه', [meeting])
    workbook = ParsedWorkbook('هنر', 'A', [offering])
    await import_workbook(session, workbook)
    section_id = await session.scalar(select(Section.id))
    for col in (Classroom.type, Course.required_room_type, Section.required_room_type):
        assert await session.scalar(select(col)) == kind.code
    kind.is_active = False
    await session.commit()
    with pytest.raises(HTTPException) as exc:
        await import_workbook(session, workbook)
    assert exc.value.status_code == 422
    assert await session.scalar(select(Section.id)) == section_id


async def test_demo_seed_refuses_archived_kind_before_writing(session, monkeypatch):
    from fastapi import HTTPException
    from app.cli import seed
    from app.models import RoomKind, Term
    from app import db

    monkeypatch.setattr(seed, 'engine', session.bind)
    monkeypatch.setattr(db, 'engine', session.bind)
    site = await session.get(RoomKind, 'computer_site')
    site.is_active = False
    await session.commit()
    with pytest.raises(HTTPException) as exc:
        await seed.seed()
    assert exc.value.status_code == 422
    assert await session.scalar(select(Term.id)) is None


@pytest.mark.parametrize('resource,field', [('classrooms','type'), ('courses','required_room_type'), ('sections','required_room_type')])
def test_writers(scheduler_client, resource, field):
    from tests.test_api_sections import _bootstrap

    client = scheduler_client
    url = '/api/' + resource
    body = {'code': 'NEW', 'name': 'new', 'capacity': 20}
    create_url = url
    if resource == 'sections':
        base = _bootstrap(client)
        body = {'course_id': base['course']['id'], 'teacher_id': base['teacher']['id'], 'population': 20}
        create_url += f"?project_id={base['project']['id']}"
    assert client.post('/api/room-kinds', json={'code':'ceramics','label':'سفال'}).status_code == 201
    assert client.post(create_url, json={**body, field:'unknown'}).status_code == 422
    row = client.post(create_url, json={**body, field:'ceramics'})
    assert row.status_code == 201 and row.json()[field] == 'ceramics'
    assert client.patch('/api/room-kinds/ceramics', json={'is_active':False}).status_code == 200
    assert client.post(create_url, json={**body, 'code':'NEW2', field:'ceramics'}).status_code == 422
    saved = client.put(f"{url}/{row.json()['id']}", json={**body, 'code':'edited', field:'ceramics'})
    assert saved.status_code == 200 and saved.json()[field] == 'ceramics'


async def test_management(scheduler_client, session):
    from tests.conftest import login_as
    from app.models.auth import Role

    client = scheduler_client
    url = '/api/room-kinds'
    data = {'code': 'ceramics', 'label': '  سفال  '}
    assert client.post(url, json=data).status_code == 201
    assert client.post(url, json=data).status_code == 409
    assert client.patch(url+'/ceramics', json={'label': 'کارگاه سفال'}).json()['label'] == 'کارگاه سفال'
    assert client.patch(url+'/normal', json={'is_active': False}).status_code == 409
    assert client.patch(url+'/ceramics', json={'code': 'other'}).status_code == 422
    assert client.post(url, json={**data, 'label':'   '}).status_code == 422
    assert client.post(url, json={**data, 'code':'A-B'}).status_code == 422
    assert client.delete(url+'/ceramics').status_code == 405
    await login_as(client, session, 'education', Role.EDUCATION_ADMIN)
    codes = [r['code'] for r in client.get(url).json()]
    assert 'normal' in codes and codes == sorted(codes)
    assert client.post(url, json=data).status_code == 403
    assert client.patch(url+'/ceramics', json={'is_active': False}).status_code == 403


async def test_seed_preserves_edits(session):
    from app.models import RoomKind
    from app.services.room_kinds import seed_room_kinds

    await seed_room_kinds(session)
    lab = await session.get(RoomKind, "lab")
    lab.label = "edited"
    lab.is_active = False
    await session.commit()
    await seed_room_kinds(session)
    rows = (await session.scalars(select(RoomKind))).all()
    assert {r.code for r in rows} == {"normal", "computer_site", "lab", "workshop", "gallery", "gym", "painting", "welding", "electrical"}
    assert (lab.label, lab.is_active) == ("edited", False)
