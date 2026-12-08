"""API tests with an in-memory Supabase that applies the same ownership rules as schema.sql."""
import copy
import itertools
import json
import os
import sys
import uuid

import httpx
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient  # noqa: E402

from app import main, models  # noqa: E402
from app.supa import Supabase, SupabaseError  # noqa: E402

CASE_CHILD = {"case_id", "owner"}


class FakeSupabase:
    def __init__(self):
        self.users = {}            # token -> user
        self.tables = {t: [] for t in ("profiles", "cases", "chats", "documents", "messages", "events", "audit_log")}
        self.files = {}
        self.ids = itertools.count(1)

    def add_user(self, name):
        user = {"id": str(uuid.uuid4()), "email": f"{name}@x.sa"}
        token = "tok-" + name
        self.users[token] = user
        self.tables["profiles"].append({"id": user["id"], "full_name": name})
        return token, user

    def get_user(self, token):
        if token not in self.users:
            raise SupabaseError(401, "bad token")
        return self.users[token]

    # ---- auth, like Supabase with email confirmation on ----
    passwords = None
    emails = None

    def _auth(self):
        if self.passwords is None:
            self.passwords, self.emails = {}, []

    def sign_up(self, email, password, full_name, redirect_to=None):
        self._auth()
        if email in self.passwords:          # Supabase hides it: a user with no identities, no email sent
            return {"id": "x", "email": email, "identities": []}
        self.passwords[email] = password
        self.emails.append(("confirm", email, redirect_to))
        return {"id": "new", "email": email, "identities": [{"id": "i"}]}

    def sign_in(self, email, password):
        self._auth()
        if self.passwords.get(email) != password:
            raise SupabaseError(400, "Invalid login credentials")
        token = next((t for t, u in self.users.items() if u["email"] == email), None)
        return {"access_token": token, "refresh_token": "r", "expires_in": 3600, "user": {"id": "u"}}

    def resend_confirmation(self, email, redirect_to=None):
        self._auth(); self.emails.append(("confirm", email, redirect_to))

    def send_password_reset(self, email, redirect_to=None):
        self._auth(); self.emails.append(("reset", email, redirect_to))

    def update_user(self, token, password=None, data=None):
        self._auth()
        user = self.get_user(token)
        if password:
            self.passwords[user["email"]] = password
        if data:
            user.setdefault("user_metadata", {}).update(data)
        return user

    def uid(self, token):
        return self.get_user(token)["id"]

    def visible(self, token, table):
        key = "id" if table == "profiles" else "owner"
        return [r for r in self.tables[table] if r[key] == self.uid(token)]

    def select(self, token, table, filters=None, order=None, limit=None, columns="*"):
        rows = [r for r in self.visible(token, table)
                if all(str(r.get(c)).lower() == str(v).lower() for c, v in (filters or {}).items())]
        if order:
            column, _, direction = order.partition(".")
            rows.sort(key=lambda r: r[column], reverse=direction == "desc")
        if limit:
            rows = rows[:limit]
        if columns != "*":
            rows = [{c: r[c] for c in columns.split(",")} for r in rows]
        return copy.deepcopy(rows)

    def check(self, token, row):
        """the with-check part of the policies: a case or chat you point at must be yours"""
        for column, table in (("case_id", "cases"), ("chat_id", "chats")):
            if row.get(column) and not any(r["id"] == row[column] for r in self.visible(token, table)):
                raise SupabaseError(403, "row level security")

    def select_all(self, token, table, filters=None, order=None, columns="*", page=1000):
        return self.select(token, table, filters, order, None, columns)

    def insert_many(self, token, table, rows):
        for row in rows:                     # all or nothing, like one PostgREST request
            self.check(token, row)
        return [self.insert(token, table, row) for row in rows]

    def upsert(self, token, table, row):
        mine = [r for r in self.visible(token, table) if r["id"] == row["id"]]
        if any(r["id"] == row["id"] for r in self.tables[table]) and not mine:
            raise SupabaseError(403, "row level security")     # someone else's id
        if mine:
            self.check(token, row)
            mine[0].update(row)
            return copy.deepcopy(mine[0])
        return self.insert(token, table, row)

    def delete(self, token, table, filters):
        gone = [r for r in self.visible(token, table) if all(str(r.get(c)) == str(v) for c, v in filters.items())]
        for r in gone:
            self.tables[table].remove(r)
            # on delete cascade
            children = {"cases": [("chats", "case_id"), ("messages", "case_id"), ("documents", "case_id"), ("events", "case_id")],
                        "chats": [("messages", "chat_id")]}.get(table, [])
            for child, column in children:
                for c in [c for c in self.tables[child] if c.get(column) == r["id"]]:
                    self.delete(token, child, {"id": c["id"]})
        return copy.deepcopy(gone)

    def insert(self, token, table, row):
        row = dict(row, owner=self.uid(token))
        self.check(token, row)
        row.setdefault("id", str(uuid.uuid4()) if table not in ("messages", "audit_log") else next(self.ids))
        if table == "chats":
            row.setdefault("updated_at", row["created_at"] if "created_at" in row else f"{next(self.ids):08d}")
        row.setdefault("created_at", f"{next(self.ids):08d}")
        if table == "documents":
            row.setdefault("status", "uploaded")
        if table == "events":
            row.setdefault("done", False)
        self.tables[table].append(row)
        return copy.deepcopy(row)

    def update(self, token, table, filters, values):
        rows = [r for r in self.visible(token, table) if all(str(r.get(c)) == str(v) for c, v in filters.items())]
        for r in rows:
            r.update(values)
        return copy.deepcopy(rows)

    def upload(self, token, path, data, content_type):
        if path.split("/")[0] != self.uid(token):
            raise SupabaseError(403, "storage policy")
        self.files[path] = data

    def download(self, token, path):
        if path.split("/")[0] != self.uid(token):
            raise SupabaseError(404, "not found")
        return self.files[path]


FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


@pytest.fixture(scope="session")
def engine():
    from app.engine import Engine
    return Engine(os.path.join(FIXTURES, "laws.jsonl"), None)


@pytest.fixture
def setup(engine, monkeypatch):
    # the tests use fakes, never the real models: whatever backend/.env says, Kraken and deep.sa are off here
    monkeypatch.setattr(main.config, "KRAKEN_MODEL", "")
    monkeypatch.setattr(main.config, "DEEPSA_API_KEY", "")
    monkeypatch.setattr(main.config, "ALLOW_GUESTS", False)
    db = FakeSupabase()
    main.app.dependency_overrides[main.get_db] = lambda: db
    sent = []

    def generate(messages, max_tokens=1500):
        sent.append(messages)
        if "استعلامات بحث" in messages[0]["content"]:      # the query rewrite call
            return "سقوط الحضانة"
        return "تسقط الحضانة بزواج الحاضنة [1]"

    models.set_engine(engine)
    models.set_generate(generate)
    models.set_ocr(None)
    yield TestClient(main.app), db, sent
    main.app.dependency_overrides.clear()
    models.set_generate(None)
    models.set_engine(None)
    models.set_ocr(None)


def auth(token):
    return {"Authorization": "Bearer " + token}


def answers(sent):
    """the answer calls only (not the query rewrites)"""
    return [m for m in sent if "استعلامات بحث" not in m[0]["content"]]


def test_needs_login(setup):
    client, db, _ = setup
    assert client.get("/cases").status_code == 401
    assert client.get("/cases", headers=auth("fake")).status_code == 401
    assert client.post("/ask", data={"payload": json.dumps({"question": "سؤال؟"})}).status_code == 401


def test_engine_reads_laws(engine):
    stats = engine.stats()
    assert stats["articles"] == 3 and stats["repealed_chunks"] == 1
    hits = engine.sources(engine.retrieve("متى تسقط الحضانة"))
    assert hits[0]["law"] == "نظام الأحوال الشخصية"
    assert all(h["article"] != "المادة الثانية عشرة" for h in engine.sources(engine.retrieve("مكاتب العمل")))
    exact = engine.sources(engine.retrieve("المادة التاسعة بعد المائة من نظام العمل"))
    assert exact[0]["article"] == "المادة التاسعة بعد المائة" and exact[0]["score"] == 1.0
    assert "[تعديلات]" in engine.articles[1]["text"]                 # BOE amendments go with the article
    assert engine.repealed_mentions("وفق المادة 12 من نظام العمل") == ["المادة (12) من نظام العمل: ملغاة"]


def test_attached_document_feeds_the_search(engine):
    from app.engine import answer
    doc = "[عقد.pdf]\nيستحق العامل إجازة سنوية وفق المادة التاسعة بعد المائة من نظام العمل"
    result = answer(engine, "ما حكم البند المذكور في الملف؟", lambda m, n: "", documents=doc, rewrite=False)
    assert result["sources"][0]["article"] == "المادة التاسعة بعد المائة"


def test_search_survives_deepsa_failure(engine, monkeypatch):
    import numpy as np
    from app import deepsa
    monkeypatch.setattr(engine, "vectors", np.ones((len(engine.chunks), 4), dtype=np.float32))
    monkeypatch.setattr(engine, "embedded", len(engine.chunks))
    monkeypatch.setattr(deepsa, "ready", lambda: True)

    def expired(*a, **k):
        raise deepsa.DeepSAError("HTTP 401 subscription expired")
    monkeypatch.setattr(engine, "query_vector", expired)
    hits = engine.sources(engine.retrieve("متى تسقط الحضانة في نظام الأحوال الشخصية"))
    assert hits and hits[0]["law"] == "نظام الأحوال الشخصية"      # BM25 still finds it


def test_app_ask_contract(setup):
    client, db, sent = setup
    a, _ = db.add_user("a")
    payload = {"question": "موكلي المدعو خالد العتيبي هويته 1012345678 يسأل: متى تسقط الحضانة؟", "tool": None,
               "lang": "ar", "case_id": "local1",
               "history": [{"role": "user", "content": "سؤال سابق"}, {"role": "assistant", "content": "جواب سابق"}]}
    r = client.post("/ask", data={"payload": json.dumps(payload)}, headers=auth(a))
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) >= {"answer", "sources", "warnings", "rewrites", "not_found"}
    assert body["sources"][0] == {**body["sources"][0], "n": 1, "source": "BOE", "law": "نظام الأحوال الشخصية",
                                  "status": "سارية", "url": "https://laws.boe.gov.sa/a1"}
    assert body["rewrites"] == ["سقوط الحضانة"]
    sent_text = json.dumps(sent, ensure_ascii=False)
    assert "1012345678" not in sent_text and "خالد العتيبي" not in sent_text   # masked before deep.sa
    roles = [m["role"] for m in answers(sent)[0]]
    assert roles == ["system", "user", "assistant", "user"]                    # history sent
    assert any(e["action"] == "ask" for e in db.tables["audit_log"])


def test_app_ask_reads_attached_files(setup):
    client, db, sent = setup
    a, _ = db.add_user("a")
    files = [("files", ("عقد.txt", "عقد عمل بين الطرفين، وفق المادة 12 من نظام العمل".encode(), "text/plain")),
             ("files", ("scan.png", b"\x89PNG....", "image/png"))]
    r = client.post("/ask", data={"payload": json.dumps({"question": "", "tool": "case"})}, files=files, headers=auth(a))
    assert r.status_code == 200, r.text
    warnings = r.json()["warnings"]
    assert any("scan.png" in w for w in warnings)                   # no Kraken here: the scan is skipped, said so
    assert "المادة (12) من نظام العمل: ملغاة" in warnings           # repealed article cited in the contract
    assert "عقد عمل بين الطرفين" in answers(sent)[0][-1]["content"]


def test_ocr_tool_shows_the_scan_text(setup):
    client, db, sent = setup
    a, _ = db.add_user("a")
    models.set_ocr(lambda data, name: "صك حكم رقم 447001")
    r = client.post("/ask", data={"payload": json.dumps({"question": "", "tool": "ocr"})},
                    files=[("files", ("IMG_4857.png", b"\x89PNG....", "image/png"))], headers=auth(a))
    assert r.status_code == 200, r.text
    assert "صك حكم رقم 447001" in r.json()["answer"]            # the text itself, not a summary
    assert answers(sent) == []                                  # nothing sent to the model


def test_ocr_tool_with_a_question_answers_it(setup):
    client, db, sent = setup
    a, _ = db.add_user("a")
    models.set_ocr(lambda data, name: "عقد عمل بين الطرفين")
    r = client.post("/ask", data={"payload": json.dumps({"question": "ما حقوق العامل هنا؟", "tool": "ocr"})},
                    files=[("files", ("scan.png", b"\x89PNG....", "image/png"))], headers=auth(a))
    assert r.status_code == 200, r.text
    assert "عقد عمل بين الطرفين" in answers(sent)[0][-1]["content"]


def test_app_ocr_endpoint(setup):
    client, db, _ = setup
    a, _ = db.add_user("a")
    r = client.post("/ocr", files={"file": ("x.txt", "نص".encode(), "text/plain")}, headers=auth(a))
    assert r.json() == {"text": "نص"}
    assert client.post("/ocr", files={"file": ("x.png", b"\x89PNG..", "image/png")}, headers=auth(a)).status_code == 503
    assert client.post("/ocr", files={"file": ("x.exe", b"MZ..", "application/x")}, headers=auth(a)).status_code == 415
    models.set_ocr(lambda data, name: "حكمت [[المحكمه]]")
    assert client.post("/ocr", files={"file": ("x.png", b"\x89PNG..", "image/png")}, headers=auth(a)).json()["text"] == "حكمت [[المحكمه]]"


def test_guests_when_allowed(setup, monkeypatch):
    client, db, _ = setup
    monkeypatch.setattr(main.config, "ALLOW_GUESTS", True)
    r = client.post("/ask", data={"payload": json.dumps({"question": "متى تسقط الحضانة؟"})})
    assert r.status_code == 200


def test_lawyer_sees_only_own_cases(setup):
    client, db, _ = setup
    a, _ = db.add_user("a")
    b, _ = db.add_user("b")
    case = client.post("/cases", json={"title": "حضانة", "parties": ["خالد العتيبي"]}, headers=auth(a)).json()
    assert client.get(f"/cases/{case['id']}", headers=auth(b)).status_code == 404
    assert client.get("/cases", headers=auth(b)).json() == []
    assert client.post(f"/cases/{case['id']}/ask", json={"question": "سؤال؟"}, headers=auth(b)).status_code == 404
    assert client.get("/cases/not-a-uuid", headers=auth(a)).status_code == 404


def test_case_ask_masks_saves_memory_and_sends_history(setup):
    client, db, sent = setup
    a, _ = db.add_user("a")
    case = client.post("/cases", json={"title": "حضانة", "parties": ["خالد العتيبي"]}, headers=auth(a)).json()

    first = client.post(f"/cases/{case['id']}/ask",
                        json={"question": "موكلي خالد العتيبي يسأل: متى تسقط الحضانة؟"}, headers=auth(a))
    assert first.status_code == 200, first.text
    assert "خالد" not in json.dumps(sent, ensure_ascii=False)
    assert len(answers(sent)[0]) == 2

    client.post(f"/cases/{case['id']}/ask", json={"question": "وهل يعود الحق؟"}, headers=auth(a))
    second = answers(sent)[1]
    assert [m["role"] for m in second] == ["system", "user", "assistant", "user"]
    assert "خالد" not in json.dumps(second, ensure_ascii=False)
    assert "[الطرف_أ]" in second[1]["content"]

    history = client.get(f"/cases/{case['id']}/messages", headers=auth(a)).json()
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert history[0]["content"].startswith("موكلي خالد")


def test_history_turn_with_leak_is_not_sent(setup):
    client, db, sent = setup
    a, _ = db.add_user("a")
    case = client.post("/cases", json={"title": "x", "parties": ["خالد العتيبي"]}, headers=auth(a)).json()
    db.insert(a, "messages", {"case_id": case["id"], "role": "user", "content": "هل يحق لخالد الاستئناف؟"})
    db.insert(a, "messages", {"case_id": case["id"], "role": "assistant", "content": "نعم"})
    client.post(f"/cases/{case['id']}/ask", json={"question": "ما مدة الاستئناف؟"}, headers=auth(a))
    assert "خالد" not in json.dumps(sent, ensure_ascii=False)
    assert len(answers(sent)[0]) == 2


def test_models_not_ready(setup):
    client, db, _ = setup
    a, _ = db.add_user("a")
    case = client.post("/cases", json={"title": "x"}, headers=auth(a)).json()
    models.set_generate(None)
    reply = client.post(f"/cases/{case['id']}/ask", json={"question": "سؤال؟"}, headers=auth(a))
    assert reply.status_code == 503 and "model" in reply.json()["detail"]
    assert client.get("/health").json()["models"]["ocr_scans"] is False


def test_upload_checks_real_type_and_ocr(setup):
    client, db, _ = setup
    a, user = db.add_user("a")
    case = client.post("/cases", json={"title": "x"}, headers=auth(a)).json()
    bad = client.post(f"/cases/{case['id']}/documents", headers=auth(a),
                      files={"file": ("x.pdf", b"MZ not a pdf", "application/pdf")})
    assert bad.status_code == 415
    doc = client.post(f"/cases/{case['id']}/documents", headers=auth(a),
                      files={"file": ("صك.png", b"\x89PNG....", "image/png")}).json()
    assert doc["file_path"].startswith(user["id"] + "/") and doc["file_name"] == "صك.png"

    assert client.post(f"/documents/{doc['id']}/ocr", headers=auth(a)).status_code == 503
    models.set_ocr(lambda data, name: "حكمت [[المحكمه]]")
    done = client.post(f"/documents/{doc['id']}/ocr", headers=auth(a)).json()
    assert done["status"] == "ocr_done" and done["text"] == "حكمت [[المحكمه]]"


def test_deadline_and_reminders(setup):
    client, db, _ = setup
    a, _ = db.add_user("a")
    case = client.post("/cases", json={"title": "شركة"}, headers=auth(a)).json()
    event = client.post(f"/cases/{case['id']}/deadlines", json={"start_date": "2026-12-02"}, headers=auth(a)).json()
    assert event["date"] == "2027-01-03" and event["approved"] is False
    assert client.get("/reminders", params={"today": "2027-01-03"}, headers=auth(a)).json() == []
    client.patch(f"/events/{event['id']}", json={"approved": True}, headers=auth(a))
    due = client.get("/reminders", params={"today": "2027-01-03"}, headers=auth(a)).json()
    assert due[0]["status"] == "اليوم" and due[0]["event_id"] == event["id"]
    bad = client.post(f"/cases/{case['id']}/deadlines", json={"start_date": "2026-12-02", "case_type": "x"},
                      headers=auth(a))
    assert bad.status_code == 422


def test_supabase_client_sends_user_token():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path == "/rest/v1/cases":
            return httpx.Response(200, json=[{"id": "1"}])
        return httpx.Response(400, json={"msg": "Invalid login credentials"})

    db = Supabase("https://p.supabase.co", "anon", transport=httpx.MockTransport(handler))
    assert db.select("user-token", "cases", {"id": "1"}) == [{"id": "1"}]
    assert seen[0].headers["authorization"] == "Bearer user-token"
    assert seen[0].url.params["id"] == "eq.1"
    with pytest.raises(SupabaseError) as error:
        db.sign_in("a@b.sa", "wrong")
    assert error.value.message == "Invalid login credentials"


# ---------- chats saved in the account ----------

def ask_in_chat(client, token, chat_id, question, **extra):
    payload = {"question": question, "tool": None, "lang": "ar", "chat_id": chat_id, "chat_title": question[:20], **extra}
    r = client.post("/ask", data={"payload": json.dumps(payload)}, headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


def test_ask_saves_chat_and_sync_returns_it(setup):
    client, db, sent = setup
    token, _ = db.add_user("lawyer")
    case_id = str(uuid.uuid4())
    assert client.post("/cases", json={"id": case_id, "title": "قضية حضانة", "number": "123"},
                       headers=auth(token)).json()["id"] == case_id
    chat_id = str(uuid.uuid4())
    first = ask_in_chat(client, token, chat_id, "متى تسقط الحضانة؟", case_id=case_id)
    assert first["saved"] is True

    data = client.get("/sync", headers=auth(token)).json()
    assert [c["number"] for c in data["cases"]] == ["123"]
    chat = data["chats"][0]
    assert chat["id"] == chat_id and chat["case_id"] == case_id
    assert [m["role"] for m in chat["messages"]] == ["user", "assistant"]
    assert chat["messages"][0]["content"] == "متى تسقط الحضانة؟"
    assert chat["messages"][1]["sources"] and "not_found" in chat["messages"][1]["meta"]

    # a new answer replaces the last one, the question is not saved twice
    ask_in_chat(client, token, chat_id, "متى تسقط الحضانة؟", regenerate=True)
    roles = [m["role"] for m in client.get("/sync", headers=auth(token)).json()["chats"][0]["messages"]]
    assert roles == ["user", "assistant"]


def test_guest_answer_is_not_saved(setup, monkeypatch):
    client, db, sent = setup
    monkeypatch.setattr(main.config, "ALLOW_GUESTS", True)
    payload = {"question": "متى تسقط الحضانة؟", "chat_id": str(uuid.uuid4())}
    r = client.post("/ask", data={"payload": json.dumps(payload)})
    assert r.status_code == 200 and r.json()["saved"] is False
    assert db.tables["chats"] == [] and db.tables["messages"] == []


def test_saving_failure_does_not_lose_the_answer(setup, monkeypatch):
    client, db, sent = setup
    token, _ = db.add_user("lawyer")

    def down(*a, **k):
        raise SupabaseError(503, "database down")
    monkeypatch.setattr(db, "upsert", down)
    result = ask_in_chat(client, token, str(uuid.uuid4()), "متى تسقط الحضانة؟")
    assert result["answer"] and result["saved"] is False


def test_chat_rename_move_delete_and_privacy(setup):
    client, db, sent = setup
    token, _ = db.add_user("a")
    other, _ = db.add_user("b")
    case_id = client.post("/cases", json={"title": "قضية"}, headers=auth(token)).json()["id"]
    chat_id = str(uuid.uuid4())
    assert client.put(f"/chats/{chat_id}", json={"title": "محادثة"}, headers=auth(token)).status_code == 200
    ask_in_chat(client, token, chat_id, "متى تسقط الحضانة؟")

    r = client.patch(f"/chats/{chat_id}", json={"title": "اسم جديد", "case_id": case_id}, headers=auth(token))
    assert r.json()["title"] == "اسم جديد" and r.json()["case_id"] == case_id
    assert client.patch(f"/chats/{chat_id}", json={"case_id": None}, headers=auth(token)).json()["case_id"] is None

    # another lawyer: cannot see, change, delete it, or put a chat into someone else's case
    assert client.get("/sync", headers=auth(other)).json()["chats"] == []
    assert client.patch(f"/chats/{chat_id}", json={"title": "x"}, headers=auth(other)).status_code == 404
    assert client.delete(f"/chats/{chat_id}", headers=auth(other)).status_code == 404
    assert client.put(f"/chats/{uuid.uuid4()}", json={"case_id": case_id}, headers=auth(other)).status_code == 404
    assert client.put(f"/chats/{chat_id}", json={"title": "steal"}, headers=auth(other)).status_code == 403

    assert client.delete(f"/chats/{chat_id}", headers=auth(token)).status_code == 200
    assert db.tables["chats"] == [] and not [m for m in db.tables["messages"] if m.get("chat_id")]


def test_delete_case_takes_its_chats_and_delete_everything(setup):
    client, db, sent = setup
    token, _ = db.add_user("lawyer")
    case_id = client.post("/cases", json={"title": "قضية"}, headers=auth(token)).json()["id"]
    inside, outside = str(uuid.uuid4()), str(uuid.uuid4())
    ask_in_chat(client, token, inside, "متى تسقط الحضانة؟", case_id=case_id)
    ask_in_chat(client, token, outside, "متى تسقط الحضانة؟")
    assert client.delete(f"/cases/{case_id}", headers=auth(token)).status_code == 200
    assert [c["id"] for c in client.get("/sync", headers=auth(token)).json()["chats"]] == [outside]
    assert client.delete("/sync", headers=auth(token)).status_code == 200
    assert client.get("/sync", headers=auth(token)).json() == {"cases": [], "chats": []}


def test_greeting_is_answered_by_the_model_without_search(setup):
    client, db, sent = setup
    token, _ = db.add_user("lawyer")
    models.set_generate(lambda m, n=1500: (sent.append(m), "وعليكم السلام! كيف أساعدك؟")[1])
    r = client.post("/ask", data={"payload": json.dumps({"question": "السلام عليكم"})}, headers=auth(token)).json()
    assert r["answer"] == "وعليكم السلام! كيف أساعدك؟" and r["sources"] == [] and not r["not_found"]
    assert len(sent) == 1 and "مُعين" in sent[0][0]["content"] and "المواد:" not in sent[0][-1]["content"]


def test_greeting_falls_back_when_the_model_fails(engine):
    from app.engine import answer

    def down(messages, n):
        raise RuntimeError("deep.sa down")
    r = answer(engine, "شكرا جزيلا", down)
    assert r["answer"].startswith("العفو") and r["sources"] == []


def test_off_topic_message_gets_a_chat_reply_not_a_search(engine):
    from app.engine import answer
    calls = []

    def generate(messages, n):
        calls.append(messages[0]["content"])
        if "استعلامات بحث" in messages[0]["content"]:
            return "NOT_LEGAL"
        return "أنا متخصص في الأنظمة السعودية، اسألني عن نظام أو مادة."
    r = answer(engine, "احكي لي نكتة", generate)
    assert r["sources"] == [] and "الأنظمة السعودية" in r["answer"] and len(calls) == 2


def test_an_attached_document_is_never_dropped_for_a_chat_reply(engine):
    # the model calls the request "not legal", but there is a document: it is still read with the laws
    from app.engine import answer
    seen = []

    def generate(messages, n):
        if "استعلامات بحث" in messages[0]["content"]:
            return "NOT_LEGAL"
        seen.append(messages[-1]["content"])
        return "ملخص الوثيقة"
    r = answer(engine, "لخّص الوثائق المرفقة", generate, documents="عقد عمل بين الطرفين والأجر الشهري")
    assert r["answer"] == "ملخص الوثيقة"
    assert any("عقد عمل بين الطرفين" in m for m in seen)


def test_off_topic_explained_by_the_model_instead_of_not_legal(engine):
    # the model wrote a sentence ("لا يوجد سؤال نظامي") instead of the NOT_LEGAL word
    from app.engine import answer

    def generate(messages, n):
        if "استعلامات بحث" in messages[0]["content"]:
            return "لا يوجد سؤال نظامي في الاستعلام."
        return "لا آكل الطعام، لكني أساعدك في الأنظمة السعودية."
    r = answer(engine, "تحب بيت الشاورما؟", generate)
    assert not r["not_found"] and r["sources"] == [] and "الأنظمة" in r["answer"]


def test_off_topic_the_search_found_nothing_for_gets_a_reply(engine):
    # the model treated it as legal, the search found nothing: the check turns it into a chat reply
    from app.engine import answer

    def generate(messages, n):
        if "استعلامات بحث" in messages[0]["content"]:
            return "zzzz qqqq"
        if "فاكتب هذه الجملة وحدها" in messages[0]["content"] and "المواد:" not in messages[-1]["content"]:
            return "أنا متخصص في الأنظمة السعودية فقط."
        return "لم أجد نصًا نظاميًا يجيب عن هذا السؤال."
    r = answer(engine, "zzzz qqqq", generate)
    assert not r["not_found"] and "متخصص" in r["answer"]


def test_dialect_question_searched_again_with_the_formal_wording(engine):
    # the dialect wording finds nothing useful; the model's formal query finds the article
    from app.engine import answer
    searches = []
    real = engine.retrieve

    def retrieve(text, rewrites=()):
        searches.append(text)
        return real(text, rewrites)
    engine.retrieve = retrieve

    def generate(messages, n):
        if "استعلامات بحث" in messages[0]["content"]:
            return "zzzz qqqq"
        return "لم أجد نصًا نظاميًا يجيب عن هذا السؤال."
    try:
        answer(engine, "مديري فصلني وش أسوي", generate)
    finally:
        engine.retrieve = real
    assert searches[0] == "مديري فصلني وش أسوي" and searches[-1] == "zzzz qqqq"


def test_article_numbers_above_one_hundred():
    from app.engine import article_number
    assert article_number('المادة السابعة والثمانون بعد المائة :') == '187'
    assert article_number('المادة التاسعة بعد المائة') == '109'
    assert article_number('المادة الحادية عشرة بعد الثلاثمائة') == '311'
    assert article_number('المادة الخمسون') == '50' and article_number('المادة (95):') == '95'


def test_legal_question_with_no_text_still_says_not_found(engine):
    from app.engine import answer

    def generate(messages, n):
        if "استعلامات بحث" in messages[0]["content"]:
            return "zzzz qqqq"
        return "لم أجد نصًا نظاميًا يجيب عن هذا السؤال."
    r = answer(engine, "zzzz qqqq", generate)
    assert r["not_found"] and r["sources"] == []


def test_short_follow_up_is_checked_with_the_previous_question(engine):
    from app.engine import answer
    seen = []

    def generate(messages, n):
        if "استعلامات بحث" in messages[0]["content"]:
            seen.append(messages[-1]["content"])
            return "سقوط الحضانة"
        return "تسقط الحضانة بزواج الحاضنة [1]"
    history = [{"role": "user", "content": "متى تسقط الحضانة؟"}, {"role": "assistant", "content": "..."}]
    r = answer(engine, "وضح أكثر", generate, history=history)
    assert "السؤال السابق: متى تسقط الحضانة؟" in seen[0] and r["sources"]


def test_not_found_answer_lists_no_sources(engine):
    from app.engine import answer, NOT_FOUND
    result = answer(engine, "متى تسقط الحضانة", lambda m, n: NOT_FOUND, rewrite=False)
    assert result["not_found"] and result["sources"] == []

# ---------- account flows ----------

SITE = "https://muinweb.z1.web.core.windows.net"


def test_signup_sends_link_back_to_our_site_and_spots_existing_emails(setup, monkeypatch):
    client, db, _ = setup
    monkeypatch.setattr(main.config, "CORS_ORIGINS", [SITE])
    r = client.post("/auth/signup", json={"email": "n@x.sa", "password": "12345678", "full_name": "N"}, headers={"Origin": SITE})
    assert r.json() == {"confirm_email": True} and db.emails[-1] == ("confirm", "n@x.sa", SITE)
    r = client.post("/auth/signup", json={"email": "n@x.sa", "password": "12345678", "full_name": "N"})
    assert r.status_code == 409 and "already registered" in r.json()["detail"]
    # a site that is not ours: Supabase's own Site URL is used
    client.post("/auth/resend", json={"email": "n@x.sa"}, headers={"Origin": "https://evil.example"})
    assert db.emails[-1] == ("confirm", "n@x.sa", None)


def test_password_reset_never_reveals_whether_the_email_exists(setup, monkeypatch):
    client, db, _ = setup

    def unknown(email, redirect_to=None):
        raise SupabaseError(400, "User not found")
    monkeypatch.setattr(db, "send_password_reset", unknown)
    r = client.post("/auth/recover", json={"email": "nobody@x.sa"})
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_change_password_checks_the_current_one(setup):
    client, db, _ = setup
    token, user = db.add_user("lawyer")
    db._auth(); db.passwords[user["email"]] = "old-pass-1"
    r = client.post("/auth/password", json={"password": "new-pass-1", "current_password": "wrong"}, headers=auth(token))
    assert r.status_code == 403 and db.passwords[user["email"]] == "old-pass-1"
    r = client.post("/auth/password", json={"password": "new-pass-1", "current_password": "old-pass-1"}, headers=auth(token))
    assert r.status_code == 200 and db.passwords[user["email"]] == "new-pass-1"
    # after a reset link the user is signed in and sets a new one without the old
    assert client.post("/auth/password", json={"password": "newer-pass"}, headers=auth(token)).status_code == 200
    assert client.post("/auth/password", json={"password": "short"}, headers=auth(token)).status_code == 422
    assert client.post("/auth/password", json={"password": "newer-pass"}).status_code == 401


def test_rename_is_saved_to_the_account(setup):
    client, db, _ = setup
    token, user = db.add_user("lawyer")
    r = client.patch("/me", json={"full_name": " Sara "}, headers=auth(token))
    assert r.json() == {"full_name": "Sara"} and client.get("/me", headers=auth(token)).json()["full_name"] == "Sara"
    assert user["user_metadata"]["full_name"] == "Sara"
