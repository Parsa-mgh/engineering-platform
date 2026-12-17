import io
from fastapi.testclient import TestClient
from api.main import app
from core import store
from core.template import build_default_template
import pytest

XLSX_TYPE="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

@pytest.fixture
def client(tmp_path,monkeypatch):
    store.init_db(tmp_path/"api.db")
    monkeypatch.setenv("PID_SECRET_KEY","legacy-api-test-secret")
    with TestClient(app) as c:
        user=c.post("/api/auth/register",json={"email":"api-test@example.com","password":"legacy-password"}).json()
        c.headers.update({"X-API-Key":user["api_key"]})
        yield c

def test_health(client):
    response=client.get("/health")
    assert response.status_code==200 and response.json()["status"]=="ok"

def test_extract_rejects_non_pdf(client):
    response=client.post("/api/extract",files={"file":("not-a-pdf.txt",b"plain text","text/plain")})
    assert response.status_code==400

def test_template_endpoint_returns_filled_xlsx(client,tmp_path):
    path=tmp_path/"customer.xlsx"; build_default_template(str(path))
    response=client.post("/api/template",files={"template.xlsx":("customer.xlsx",io.BytesIO(path.read_bytes()),XLSX_TYPE)},
        data={"context":'{"PROJECT":"Unit 100","REV":"B"}'})
    assert response.status_code==200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2]==b"PK"

def test_default_template_endpoint_returns_xlsx(client):
    response=client.get("/api/template/default")
    assert response.status_code==200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2]==b"PK"
    assert 'filename="pid_template.xlsx"' in response.headers["content-disposition"]
