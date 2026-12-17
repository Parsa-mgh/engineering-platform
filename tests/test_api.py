import io

from fastapi.testclient import TestClient

from api.main import app
from core.template import build_default_template


client = TestClient(app)
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_extract_rejects_non_pdf():
    response = client.post(
        "/api/extract",
        files={"file": ("not-a-pdf.txt", b"plain text", "text/plain")},
    )
    assert response.status_code == 400


def test_template_endpoint_returns_filled_xlsx(tmp_path):
    template_path = tmp_path / "customer.xlsx"
    build_default_template(str(template_path))
    content = template_path.read_bytes()
    response = client.post(
        "/api/template",
        files={"template.xlsx": ("customer.xlsx", io.BytesIO(content), XLSX_TYPE)},
        data={"context": '{"PROJECT":"Unit 100","REV":"B"}'},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2] == b"PK"


def test_default_template_endpoint_returns_xlsx():
    response = client.get("/api/template/default")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(XLSX_TYPE)
    assert response.content[:2] == b"PK"
    assert 'filename="pid_template.xlsx"' in response.headers["content-disposition"]
