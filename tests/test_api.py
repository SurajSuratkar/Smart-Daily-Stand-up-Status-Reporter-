from datetime import datetime, date
from typing import Any

import pytest
from fastapi.testclient import TestClient

import main


class FakeCursor(list):
    def sort(self, key_or_list, direction=None):
        if isinstance(key_or_list, list):
            for key, order in reversed(key_or_list):
                super().sort(key=lambda item: item.get(key), reverse=order < 0)
        else:
            super().sort(key=lambda item: item.get(key_or_list), reverse=(direction or 1) < 0)
        return self


class FakeCollection:
    def __init__(self):
        self.documents = []

    def find_one(self, query):
        return next((doc for doc in self.documents if all(doc.get(k) == v for k, v in query.items())), None)

    def insert_one(self, document):
        stored = dict(document)
        stored["_id"] = object()
        self.documents.append(stored)
        document["_id"] = stored["_id"]

    def find(self, query=None):
        query = query or {}
        results = []
        for doc in self.documents:
            matches = True
            for key, expected in query.items():
                actual = doc.get(key)
                if isinstance(expected, dict):
                    if "$gte" in expected and (actual is None or actual < expected["$gte"]):
                        matches = False
                    if "$lt" in expected and (actual is None or actual >= expected["$lt"]):
                        matches = False
                elif actual != expected:
                    matches = False
            if matches:
                results.append(dict(doc))
        return FakeCursor(results)

    def aggregate(self, pipeline):
        return []

    def update_one(self, query, update):
        for doc in self.documents:
            if all(doc.get(key) == value for key, value in query.items()):
                doc.update(update.get("$set", {}))
                return type("UpdateResult", (), {"matched_count": 1})()
        return type("UpdateResult", (), {"matched_count": 0})()


class FakeDatabase:
    def __init__(self):
        self.teams = FakeCollection()
        self.standups = FakeCollection()
        self.employees = FakeCollection()

    def command(self, name):
        assert name == "ping"
        return {"ok": 1}


@pytest.fixture
def client(monkeypatch):
    database = FakeDatabase()
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-that-is-long-enough-for-jwt-signing")
    manager = {"name": "Test Manager", "email": "manager@test.local", "role": "manager", "team_id": None, "active": True}
    employee = {"name": "Test Employee", "email": "employee@test.local", "role": "employee", "team_id": 1, "active": True}
    from security import hash_password
    manager["password_hash"] = hash_password("Manager-Test-Password-2026!")
    database.employees.documents.extend([manager, employee])
    monkeypatch.setattr(main, "get_database", lambda: database)
    monkeypatch.setattr(main, "next_sequence", lambda name: 1 if name == "team_id" else 1)
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setattr(main, "start_scheduler", lambda: None)
    monkeypatch.setattr(main, "send_slack_report", lambda **kwargs: None)
    monkeypatch.setattr(main, "summarize_standups", lambda items: f"Summary for {len(items)} update(s)")
    with TestClient(main.app) as test_client:
        from security import create_access_token
        test_client.headers.update({"Authorization": "Bearer " + create_access_token(manager)})
        test_client.employee_headers = {"Authorization": "Bearer " + create_access_token(employee)}
        yield test_client


def test_health_reports_database_connected(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "connected"


def test_create_team_returns_json_without_mongodb_object_id(client):
    response = client.post("/teams", json={"name": "Development", "lead_name": "Suraj"})
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["name"] == "Development"
    assert "_id" not in body


def test_duplicate_team_id_returns_conflict(client):
    payload = {"id": 7, "name": "Development"}
    first = client.post("/teams", json=payload)
    second = client.post("/teams", json=payload)
    assert first.status_code == 201
    assert second.status_code == 409


def test_get_teams_returns_created_team(client):
    client.post("/teams", json={"name": "Development"})
    response = client.get("/teams")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "Development"


def test_submit_standup_requires_existing_team(client):
    response = client.post("/standup", headers=client.employee_headers, json={
        "team_id": 999,
        "user_name": "Suraj",
        "yesterday": "Finished API",
        "today": "Test API",
        "blockers": "None",
    })
    assert response.status_code == 404


def test_submit_and_list_standups(client):
    client.post("/teams", json={"name": "Development"})
    payload = {
        "team_id": 1,
        "user_name": "Suraj",
        "yesterday": "Completed MongoDB integration",
        "today": "Testing API",
        "blockers": "None",
    }
    created = client.post("/standup", headers=client.employee_headers, json=payload)
    assert created.status_code == 201
    assert created.json()["message"] == "Stand-up submitted successfully"
    assert "_id" not in created.json()["standup"]

    listed = client.get("/standup")
    assert listed.status_code == 200
    assert listed.json()[0]["user_name"] == "Test Employee"


def test_today_report_returns_summary(client):
    client.post("/teams", json={"name": "Development"})
    client.post("/standup", headers=client.employee_headers, json={
        "team_id": 1,
        "user_name": "Suraj",
        "yesterday": "Finished API",
        "today": "Test API",
        "blockers": "None",
    })
    response = client.get("/report/today/1")
    assert response.status_code == 200
    assert response.json()["team_id"] == 1
    assert response.json()["report"] == "Summary for 1 update(s)"


def test_risk_endpoint_rejects_invalid_days_missing(client):
    response = client.get("/risk/today/1?days_missing=0")
    assert response.status_code == 400


def test_dashboard_returns_expected_sections(client):
    client.post("/teams", json={"name": "Development"})
    response = client.get("/dashboard/today/1")
    assert response.status_code == 200
    body = response.json()
    assert body["team_id"] == 1
    assert "summary" in body
    assert "risks" in body
    assert "updates" in body


def test_protected_endpoint_rejects_anonymous_request(client):
    response = client.get("/teams", headers={"Authorization": ""})
    assert response.status_code == 401


def test_employee_cannot_open_manager_dashboard(client):
    response = client.get("/dashboard/today/1", headers=client.employee_headers)
    assert response.status_code == 403


def test_employee_identity_and_team_are_taken_from_account(client):
    client.post("/teams", json={"name": "Development"})
    response = client.post("/standup", headers=client.employee_headers, json={
        "team_id": 999,
        "user_name": "Impersonated Manager",
        "yesterday": "Finished API",
        "today": "Test API",
        "blockers": "None",
    })
    assert response.status_code == 201
    body = response.json()["standup"]
    assert body["team_id"] == 1
    assert body["user_name"] == "Test Employee"


def test_manager_can_sign_in_and_receive_token(client):
    response = client.post("/auth/login", json={
        "email": "manager@test.local",
        "password": "Manager-Test-Password-2026!",
    })
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["user"]["role"] == "manager"


def test_manager_can_create_employee_account(client):
    client.post("/teams", json={"name": "Development"})
    response = client.post("/employees", json={
        "name": "New Employee",
        "email": "new.employee@test.local",
        "password": "Temporary-Password-2026!",
        "team_id": 1,
    })
    assert response.status_code == 201
    assert response.json()["role"] == "employee"
    assert "password" not in response.json()
    assert "password_hash" not in response.json()


def test_employee_cannot_create_another_employee(client):
    response = client.post("/employees", headers=client.employee_headers, json={
        "name": "Another Employee",
        "email": "another@test.local",
        "password": "Temporary-Password-2026!",
        "team_id": 1,
    })
    assert response.status_code == 403


def test_signed_in_user_can_change_password(client):
    response = client.post("/auth/change-password", json={
        "current_password": "Manager-Test-Password-2026!",
        "new_password": "New-Manager-Password-2026!",
    })
    assert response.status_code == 200
    login_response = client.post("/auth/login", json={
        "email": "manager@test.local",
        "password": "New-Manager-Password-2026!",
    })
    assert login_response.status_code == 200
