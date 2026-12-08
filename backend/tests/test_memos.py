from fastapi.testclient import TestClient

from app import config
from app.main import app

client = TestClient(app)


def test_memo_types_list_every_type():
    types = client.get("/memos/types").json()
    keys = {t["key"] for t in types}
    assert {"appeal", "cassation", "statement_of_claim", "legal_notice"} <= keys
    appeal = next(t for t in types if t["key"] == "appeal")
    assert appeal["judgment"] and appeal["deadline"]


def test_unknown_memo_type_is_refused(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_GUESTS", True)
    r = client.post("/memos/draft", json={"memo_type": "nope", "case": {"facts": "وقائع القضية بالتفصيل هنا"}})
    assert r.status_code == 422
