import io
import os
import uuid
from fastapi.testclient import TestClient
from api.main import app
from core.template import build_default_template

os.environ.setdefault("PID_SECRET_KEY","legacy-api-test-secret")
client=TestClient(app)
_auth=client.post("/api/auth/register",json={"email":"legacy-" + str(uuid.uuid4()) + "@example.com","password":"legacy-password"}).json()
HEADERS={"X-API-Key":_auth["api_key"]}
XLSX_TYPE="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

def test_health():
    response=client.get("/health")
    assert response.status_code==200 and response.json()["status"]=="ok"

def test_extract_rejects_non_pdf():
    response=client.post("/api/extract",files={"file":("not-a-pdf.txt",b"plain text","text/plain")},headers=HEADERS)
    assert response.status_code==400

def test_template_endpoint_returns_filled_xlsx(tmp_path):
    path=tmp_path/"customer.xlsx"; build_default_template(str(path))
    response=client.post("/api/template",files={"template.xlsx":("customer.xlsx",io.BytesIO(path.read_bytes()),XLSX_TYPE)},
        data={"context":'{"PROJECT":"Unit 100","REV":"B"}'},headers=HEADERS)
    assert response.status_code==200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2]==b"PK"

def test_default_template_endpoint_returns_xlsx():
    response=client.get("/api/template/default",headers=HEADERS)
    assert response.status_code==200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2]==b"PK"
    assert 'filename="pid_template.xlsx"' in response.headers["content-disposition"]
