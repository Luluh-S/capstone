"""Full test against the real Supabase project: login, profile, case, memory, upload,
deadline, reminders, audit. It asks for your email and password itself (nothing is saved).

Run from the backend folder:
    python -m live_test            (account already confirmed)
    python -m live_test --signup   (first time: makes the account, then confirm the email)

It leaves one case named "اختبار النظام" in your account. The model is a fake one here,
so the answer text is a placeholder, not Qwen.
"""
import getpass
import struct
import sys
import zlib

from fastapi.testclient import TestClient

from app import models
from app.main import app

PARTY = "خالد العتيبي"


def tiny_png():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff")) + chunk(b"IEND", b""))


def step(name, response, expect=200):
    ok = response.status_code == expect
    print(("OK  " if ok else "FAIL"), name, response.status_code,
          "" if ok else response.text[:300])
    if not ok:
        sys.exit(1)
    return response.json()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    client = TestClient(app)
    email = input("email: ").strip()
    password = getpass.getpass("password (not shown): ")

    if "--signup" in sys.argv:
        reply = step("signup", client.post("/auth/signup", json={"email": email, "password": password,
                                                                  "full_name": "اختبار"}))
        if reply.get("confirm_email"):
            print("Open the confirmation email, click the link, then run again without --signup.")
            return

    session = step("login", client.post("/auth/login", json={"email": email, "password": password}))
    auth = {"Authorization": "Bearer " + session["access_token"]}
    step("refresh token", client.post("/auth/refresh", json={"refresh_token": session["refresh_token"]}))
    me = step("me", client.get("/me", headers=auth))
    print("     profile:", me["full_name"] or "(no name)")

    case = step("create case", client.post("/cases", headers=auth,
                                           json={"title": "اختبار النظام", "parties": [PARTY]}))
    cid = case["id"]
    assert any(c["id"] == cid for c in step("list cases", client.get("/cases", headers=auth)))

    # memory: a fake model that records what it was sent
    sent = []
    models.set_generate(lambda messages, max_tokens=1500: sent.append(messages) or "لم أجد نصًا نظاميًا يجيب عن هذا السؤال.")
    step("ask 1", client.post(f"/cases/{cid}/ask", headers=auth,
                              json={"question": f"موكلي {PARTY} يسأل: متى تسقط الحضانة؟"}))
    step("ask 2 (follow-up)", client.post(f"/cases/{cid}/ask", headers=auth, json={"question": "وهل يعود الحق؟"}))
    answer_calls = [m for m in sent if "استعلامات بحث" not in m[0]["content"]]
    roles = [m["role"] for m in answer_calls[1]]
    print(("OK  " if roles == ["system", "user", "assistant", "user"] else "FAIL"), "memory sent with 2nd question", roles)
    print(("OK  " if "خالد" not in str(sent) else "FAIL"), "party name masked before the model")
    history = step("chat history", client.get(f"/cases/{cid}/messages", headers=auth))
    print("     saved messages:", len(history))

    doc = step("upload file", client.post(f"/cases/{cid}/documents", headers=auth,
                                          files={"file": ("صك.png", tiny_png(), "image/png")}))
    step("list files", client.get(f"/cases/{cid}/documents", headers=auth))
    models.set_ocr(lambda data, name: "حكمت [[المحكمه]]")
    done = step("OCR (fake Kraken, reads the file back from storage)",
                client.post(f"/documents/{doc['id']}/ocr", headers=auth))
    print("     text:", done["text"])

    event = step("appeal deadline", client.post(f"/cases/{cid}/deadlines", headers=auth,
                                                json={"start_date": "2026-12-02"}))
    print("     last day:", event["date"], "approved:", event["approved"])
    step("approve deadline", client.patch(f"/events/{event['id']}", headers=auth, json={"approved": True}))
    due = step("reminders on the last day", client.get("/reminders", headers=auth, params={"today": event["date"]}))
    print(("OK  " if any(r.get("event_id") == event["id"] for r in due) else "FAIL"), "reminder found")

    log = step("audit log", client.get(f"/cases/{cid}/audit", headers=auth))
    print("     actions:", ", ".join(e["action"] for e in log))
    step("logout", client.post("/auth/logout", headers=auth))
    after = client.get("/cases", headers=auth).status_code
    print(("OK  " if after == 401 else "NOTE"), "old token after logout:", after)
    print("\nAll done.")


if __name__ == "__main__":
    main()
