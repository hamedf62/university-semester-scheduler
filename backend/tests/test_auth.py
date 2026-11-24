from app.services.auth import hash_password, make_token, read_token, verify_password


def test_password_hash_round_trip():
    stored = hash_password("secret123")
    assert stored != "secret123"
    assert verify_password("secret123", stored)
    assert not verify_password("wrong", stored)


def test_token_round_trip():
    token = make_token(7)
    assert read_token(token) == 7
    assert read_token(token[:-1] + "0") is None
    assert read_token("garbage") is None


async def test_login_flow_async(client, session):
    from app.models.auth import Role, User

    session.add(
        User(
            username="mgr",
            password_hash=hash_password("pass1234"),
            display_name="مدیر آموزش",
            role=Role.EDUCATION_ADMIN,
            faculty_id=None,
        )
    )
    await session.commit()

    ok = client.post("/api/auth/login", json={"username": "mgr", "password": "pass1234"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["role"] == "education_admin"

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "mgr"

    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401

    bad = client.post("/api/auth/login", json={"username": "mgr", "password": "nope"})
    assert bad.status_code == 401


async def test_scheduler_role_required_for_user_creation(client, session):
    from app.models.auth import Role, User

    session.add(
        User(
            username="expert",
            password_hash=hash_password("pass1234"),
            display_name="کارشناس",
            role=Role.DEPARTMENT_EXPERT,
            faculty_id=1,
        )
    )
    await session.commit()
    client.post("/api/auth/login", json={"username": "expert", "password": "pass1234"})

    response = client.post(
        "/api/auth/users",
        json={"username": "x", "password": "y1234567", "display_name": "z", "role": "scheduler"},
    )
    assert response.status_code == 403
