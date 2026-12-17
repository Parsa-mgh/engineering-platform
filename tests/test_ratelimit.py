from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import main
from core import ratelimit, store


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "ratelimit.db"))
    monkeypatch.setenv("PID_SECRET_KEY", "ratelimit-test-secret")
    ratelimit.reset()
    with TestClient(main.app) as test_client:
        yield test_client


def _register(client: TestClient, email: str = "rate@example.com") -> None:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "secure-password"},
    )
    assert response.status_code == 200, response.text


def test_sixth_failed_login_is_rate_limited_with_retry_after(client):
    payload = {"email": "missing@example.com", "password": "wrong-password"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=payload).status_code == 401

    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


def test_successful_login_is_allowed_after_sliding_window_expires(client, monkeypatch):
    _register(client, "window@example.com")
    clock = [100.0]
    monkeypatch.setattr(ratelimit, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(main, "LOGIN_RATE_LIMIT", 1)
    monkeypatch.setattr(main, "LOGIN_RATE_WINDOW_SEC", 10)
    payload = {"email": "window@example.com", "password": "incorrect"}

    assert client.post("/api/auth/login", json=payload).status_code == 401
    blocked = client.post("/api/auth/login", json=payload)
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "10"

    clock[0] += 11
    successful = client.post(
        "/api/auth/login",
        json={"email": "window@example.com", "password": "secure-password"},
    )
    assert successful.status_code == 200


def test_registration_is_rate_limited_per_ip(client):
    for index in range(10):
        response = client.post(
            "/api/auth/register",
            json={"email": f"user{index}@example.com", "password": "secure-password"},
        )
        assert response.status_code == 200
    blocked = client.post(
        "/api/auth/register",
        json={"email": "eleventh@example.com", "password": "secure-password"},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_cors_allows_each_configured_origin(monkeypatch, tmp_path):
    origins = ["https://app.example.com", "https://admin.example.com"]
    monkeypatch.setattr(store, "_DB_PATH", None)
    monkeypatch.setenv("PID_DB_PATH", str(tmp_path / "cors.db"))
    monkeypatch.setenv("PID_SECRET_KEY", "cors-test-secret")
    monkeypatch.setenv("PID_CORS_ORIGINS", f" {origins[0]} , ,{origins[1]} ")
    importlib.reload(main)
    try:
        with TestClient(main.app) as test_client:
            for origin in origins:
                response = test_client.options(
                    "/api/projects",
                    headers={
                        "Origin": origin,
                        "Access-Control-Request-Method": "GET",
                    },
                )
                assert response.status_code == 200
                assert response.headers["Access-Control-Allow-Origin"] == origin
    finally:
        monkeypatch.undo()
        importlib.reload(main)
