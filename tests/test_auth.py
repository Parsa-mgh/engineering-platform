import pytest
from fastapi.testclient import TestClient
from api import main
from core import auth,store

@pytest.fixture
def client(tmp_path,monkeypatch):
    store.init_db(tmp_path/"auth.db")
    monkeypatch.setenv("PID_SECRET_KEY","test-secret-key-for-auth")
    with TestClient(main.app) as c:
        yield c

def register(c,email="a@example.com",password="correct-horse"):
    r=c.post("/api/auth/register",json={"email":email,"password":password})
    assert r.status_code==200
    return r.json()

def login(c,email="a@example.com",password="correct-horse"):
    r=c.post("/api/auth/login",json={"email":email,"password":password})
    assert r.status_code==200
    return r.json()["token"]

def test_register_login_and_bearer_protected_endpoint(client):
    register(client); token=login(client)
    h={"Authorization":"Bearer "+token}
    assert client.post("/api/projects",json={"name":"Owned project"},headers=h).status_code==200
    assert client.get("/api/projects",headers=h).json()[0]["name"]=="Owned project"

def test_wrong_password_duplicate_and_short_password(client):
    register(client)
    assert client.post("/api/auth/login",json={"email":"a@example.com","password":"wrong-pass"}).status_code==401
    assert client.post("/api/auth/register",json={"email":"a@example.com","password":"another-pass"}).status_code==409
    assert client.post("/api/auth/register",json={"email":"short@example.com","password":"123"}).status_code in (400,422)

def test_api_key_header_and_bad_key(client):
    user=register(client)
    assert client.get("/api/projects",headers={"X-API-Key":user["api_key"]}).status_code==200
    assert client.get("/api/projects",headers={"X-API-Key":"bad-key"}).status_code==401

def test_users_cannot_read_each_others_projects(client):
    register(client,"a@example.com"); token_a=login(client,"a@example.com")
    h_a={"Authorization":"Bearer "+token_a}
    project=client.post("/api/projects",json={"name":"Private"},headers=h_a).json()["project_id"]
    register(client,"b@example.com"); token_b=login(client,"b@example.com")
    r=client.get("/api/projects/"+project+"/revisions",headers={"Authorization":"Bearer "+token_b})
    assert r.status_code==404

def test_make_token_requires_secret(monkeypatch):
    monkeypatch.delenv("PID_SECRET_KEY",raising=False)
    with pytest.raises(RuntimeError): auth.make_token("user-123")
