"""CRUD ofert pracy i ochrona endpointów tokenem JWT."""

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import auth_headers

OFFER = {
    "title": "Mid Python Backend Developer",
    "description": "Rozwój API i usług AI",
    "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
    "experience_level": "MID",
    "salary_min": 12000,
    "salary_max": 16000,
    "status": "OPEN",
}


def test_offers_require_token():
    with TestClient(app) as client:
        response = client.get("/offers")
    assert response.status_code == 401


def test_offer_crud_flow():
    headers = auth_headers()
    with TestClient(app) as client:
        created = client.post("/offers", json=OFFER, headers=headers)
        assert created.status_code == 201
        offer_id = created.json()["id"]
        assert len(offer_id) == 32
        assert created.json()["candidates_count"] == 0

        listed = client.get("/offers", params={"status": "OPEN"}, headers=headers)
        assert listed.status_code == 200
        assert any(item["id"] == offer_id for item in listed.json()["items"])

        fetched = client.get(f"/offers/{offer_id}", headers=headers)
        assert fetched.status_code == 200
        assert fetched.json()["title"] == OFFER["title"]

        updated = client.put(
            f"/offers/{offer_id}",
            json={**OFFER, "title": "Senior Python", "status": "CLOSED"},
            headers=headers,
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "CLOSED"

        missing = client.get("/offers/" + "ab" * 16, headers=headers)
        assert missing.status_code == 404

        deleted = client.delete(f"/offers/{offer_id}", headers=headers)
        assert deleted.status_code == 204
        assert client.get(f"/offers/{offer_id}", headers=headers).status_code == 404
