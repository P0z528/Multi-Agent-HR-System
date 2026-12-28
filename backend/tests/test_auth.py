"""Logowanie JWT, rejestracja i odrzucenie błędnego hasła."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.security import DEMO_EMAIL, DEMO_PASSWORD


def test_demo_login_and_me():
    with TestClient(app) as client:
        login = client.post(
            "/auth/login",
            json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        )
        assert login.status_code == 200
        body = login.json()
        assert body["token_type"] == "bearer"
        assert body["user"]["email"] == DEMO_EMAIL

        me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
        assert me.status_code == 200
        assert me.json()["email"] == DEMO_EMAIL


def test_wrong_password_is_unauthorized():
    with TestClient(app) as client:
        response = client.post(
            "/auth/login",
            json={"email": DEMO_EMAIL, "password": "zle-haslo"},
        )
    assert response.status_code == 401


def test_register_and_duplicate_email():
    payload = {
        "email": "rekruter@hr.local",
        "password": "sekret1",
        "full_name": "Jan Kowalski",
    }
    with TestClient(app) as client:
        created = client.post("/auth/register", json=payload)
        again = client.post("/auth/register", json=payload)
    assert created.status_code == 201
    assert created.json()["full_name"] == "Jan Kowalski"
    assert again.status_code == 409


def test_me_without_token_is_unauthorized():
    with TestClient(app) as client:
        response = client.get("/auth/me")
    assert response.status_code == 401
