"""Muin backend: login, ask (RAG), OCR, cases, documents, chat with memory, deadlines, reminders.

Run from the backend folder:
    uvicorn app.main:app --reload
"""
import datetime as dt
import json
import threading
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError, field_validator

from muin_tools.deadlines import RULES
from muin_tools.masking import mask, unmask
from muin_tools.reminders import appeal_event, due_reminders
from muin_tools.remote import LeakError, find_leaks

from . import config, engine as rag, memos, models
from .deepsa import DeepSAError
from .ocr import OcrNotReady
from .supa import Supabase, SupabaseError


def preload_laws():
    try:
        models.get_engine()
    except models.NotReady:
        pass


@asynccontextmanager
async def lifespan(app):
    # load the laws in the background, so the server answers /health at once and the first question is fast
    threading.Thread(target=preload_laws, daemon=True).start()
    yield


app = FastAPI(title="Muin backend", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])

_supabase = None


def get_db():
    global _supabase
    if _supabase is None:
        _supabase = Supabase()
    return _supabase


@app.exception_handler(SupabaseError)
def supabase_error(request, error):
    status = error.status if error.status in (400, 401, 403, 404, 409, 413, 415, 422, 429, 503) else 502
    return JSONResponse({"detail": error.message}, status_code=status)


@app.exception_handler(models.NotReady)
@app.exception_handler(OcrNotReady)
def not_ready(request, error):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(DeepSAError)
def deepsa_error(request, error):
    return JSONResponse({"detail": "the model service did not answer, try again"}, status_code=502)


# ---------- login ----------

class SignUp(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=120)


class SignIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=72)


class Refresh(BaseModel):
    refresh_token: str = Field(max_length=4096)


def session(reply):
    return {"access_token": reply["access_token"], "refresh_token": reply["refresh_token"],
            "expires_in": reply["expires_in"], "user_id": reply["user"]["id"]}


def link_target(origin):
    """Where the email links send the user back: the website that asked, if it is one of ours.
    Otherwise Supabase uses its Site URL."""
    origin = (origin or "").rstrip("/")
    return origin if origin and origin in config.CORS_ORIGINS else None


class EmailOnly(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)


@app.post("/auth/signup")
def sign_up(body: SignUp, origin: str = Header(default=""), db=Depends(get_db)):
    reply = db.sign_up(body.email, body.password, body.full_name, link_target(origin))
    if reply and reply.get("access_token"):
        return session(reply)
    # an email that already has an account: Supabase answers as if it sent a link, but sends nothing
    user = (reply or {}).get("user", reply) or {}
    if isinstance(user.get("identities"), list) and not user["identities"]:
        raise HTTPException(409, "already registered")
    # Supabase sent a confirmation email; the link signs the lawyer in
    return {"confirm_email": True}


@app.post("/auth/resend")
def resend_confirmation(body: EmailOnly, origin: str = Header(default=""), db=Depends(get_db)):
    db.resend_confirmation(body.email, link_target(origin))
    return {"ok": True}


@app.post("/auth/recover")
def password_reset(body: EmailOnly, origin: str = Header(default=""), db=Depends(get_db)):
    try:
        db.send_password_reset(body.email, link_target(origin))
    except SupabaseError as error:
        if error.status == 429 or error.status >= 500:
            raise
        # never say whether an email has an account
    return {"ok": True}


@app.post("/auth/login")
def login(body: SignIn, db=Depends(get_db)):
    return session(db.sign_in(body.email, body.password))


@app.post("/auth/refresh")
def refresh(body: Refresh, db=Depends(get_db)):
    return session(db.refresh(body.refresh_token))


class User(BaseModel):
    id: str
    email: str
    token: str


def current_user(authorization: str = Header(default=""), db=Depends(get_db)):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "login first: Authorization: Bearer <access_token>")
    try:
        user = db.get_user(token)
    except SupabaseError as error:
        if error.status >= 500:
            raise
        raise HTTPException(401, "login expired, log in again")
    return User(id=user["id"], email=user.get("email") or "", token=token)


def optional_user(authorization: str = Header(default=""), db=Depends(get_db)):
    """The logged-in lawyer, or None for a guest when ALLOW_GUESTS is on."""
    if not authorization and config.ALLOW_GUESTS:
        return None
    return current_user(authorization, db)


@app.post("/auth/logout")
def logout(user: User = Depends(current_user), db=Depends(get_db)):
    db.sign_out(user.token)
    return {"ok": True}


@app.get("/me")
def me(user: User = Depends(current_user), db=Depends(get_db)):
    profile = db.select(user.token, "profiles", {"id": user.id})
    return {"id": user.id, "email": user.email, "full_name": profile[0]["full_name"] if profile else ""}


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)


@app.patch("/me")
def update_profile(body: ProfileUpdate, user: User = Depends(current_user), db=Depends(get_db)):
    name = body.full_name.strip()
    db.update_user(user.token, data={"full_name": name})
    try:
        db.update(user.token, "profiles", {"id": user.id}, {"full_name": name})
    except SupabaseError:
        pass                # the name is kept in the account itself anyway
    return {"full_name": name}


class PasswordChange(BaseModel):
    password: str = Field(min_length=8, max_length=72)
    current_password: str | None = Field(default=None, max_length=72)   # not needed after a reset link


@app.post("/auth/password")
def change_password(body: PasswordChange, user: User = Depends(current_user), db=Depends(get_db)):
    if body.current_password is not None:
        try:
            db.sign_in(user.email, body.current_password)
        except SupabaseError as error:
            if error.status >= 500 or error.status == 429:
                raise
            raise HTTPException(403, "wrong current password")
    try:
        db.update_user(user.token, password=body.password)
    except SupabaseError as error:
        if error.status == 422:      # e.g. the same password as before
            raise HTTPException(422, error.message)
        raise
    return {"ok": True}


def audit(db, user, action, case_id=None, details=""):
    """Append-only. details must never hold unmasked names or numbers."""
    db.insert(user.token, "audit_log", {"case_id": case_id, "action": action, "details": details})


# ---------- cases ----------

def is_uuid(value):
    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


class NewCase(BaseModel):
    id: str | None = None                 # the web app makes the id, so it can use the case before the server answers
    title: str = Field(min_length=1, max_length=300)
    number: str = Field(default="", max_length=100)
    parties: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("id")
    @classmethod
    def check_id(cls, value):
        if value is not None and not is_uuid(value):
            raise ValueError("id must be a UUID")
        return value

    @field_validator("parties")
    @classmethod
    def clean_parties(cls, parties):
        return [" ".join(p.split()) for p in parties if p.strip()]


class CaseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    number: str | None = Field(default=None, max_length=100)
    parties: list[str] | None = Field(default=None, max_length=50)

    @field_validator("parties")
    @classmethod
    def clean_parties(cls, parties):
        return None if parties is None else [" ".join(p.split()) for p in parties if p.strip()]


def get_case(db, user, case_id):
    if not is_uuid(case_id):
        raise HTTPException(404, "no such case")
    rows = db.select(user.token, "cases", {"id": case_id})
    if not rows:   # another lawyer's case looks the same as a missing one
        raise HTTPException(404, "no such case")
    return rows[0]


@app.post("/cases")
def create_case(body: NewCase, user: User = Depends(current_user), db=Depends(get_db)):
    row = {"title": body.title, "number": body.number, "parties": body.parties}
    if body.id:
        row["id"] = body.id
    case = db.insert(user.token, "cases", row)
    audit(db, user, "case_created", case["id"])
    return case


@app.get("/cases")
def list_cases(user: User = Depends(current_user), db=Depends(get_db)):
    return db.select(user.token, "cases", order="created_at.desc")


@app.get("/cases/{case_id}")
def read_case(case_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    return get_case(db, user, case_id)


@app.patch("/cases/{case_id}")
def update_case(case_id: str, body: CaseUpdate, user: User = Depends(current_user), db=Depends(get_db)):
    get_case(db, user, case_id)
    values = body.model_dump(exclude_none=True)
    if not values:
        raise HTTPException(422, "nothing to change")
    case = db.update(user.token, "cases", {"id": case_id}, values)[0]
    audit(db, user, "case_updated", case_id, ",".join(sorted(values)))
    return case


@app.delete("/cases/{case_id}")
def delete_case(case_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    """The case, its chats, messages, documents rows and deadlines (the database cascades)."""
    get_case(db, user, case_id)
    db.delete(user.token, "cases", {"id": case_id})
    audit(db, user, "case_deleted", None, case_id)
    return {"ok": True}


# ---------- chats (the web app's conversations, saved in the account) ----------

class ChatIn(BaseModel):
    title: str = Field(default="", max_length=300)
    case_id: str | None = None

    @field_validator("case_id")
    @classmethod
    def check_case(cls, value):
        if value is not None and not is_uuid(value):
            raise ValueError("case_id must be a UUID")
        return value


class ChatUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    case_id: str | None = None             # send null to move the chat out of its case

    @field_validator("case_id")
    @classmethod
    def check_case(cls, value):
        if value is not None and not is_uuid(value):
            raise ValueError("case_id must be a UUID")
        return value


def get_chat(db, user, chat_id):
    if not is_uuid(chat_id):
        raise HTTPException(404, "no such chat")
    rows = db.select(user.token, "chats", {"id": chat_id})
    if not rows:
        raise HTTPException(404, "no such chat")
    return rows[0]


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def message_out(row):
    return {"id": row["id"], "role": row["role"], "content": row["content"], "sources": row.get("sources") or [],
            "meta": row.get("meta") or {}, "created_at": row["created_at"]}


@app.get("/sync")
def sync(user: User = Depends(current_user), db=Depends(get_db)):
    """Everything the web app shows for this lawyer: cases, and chats with their messages (oldest first)."""
    cases = db.select_all(user.token, "cases", order="created_at.asc", columns="id,title,number,created_at")
    chats = db.select_all(user.token, "chats", order="updated_at.desc")
    by_chat = {c["id"]: [] for c in chats}
    for m in db.select_all(user.token, "messages", order="id.asc"):
        if m.get("chat_id") in by_chat:
            by_chat[m["chat_id"]].append(message_out(m))
    return {"cases": cases, "chats": [{**c, "messages": by_chat[c["id"]]} for c in chats]}


@app.put("/chats/{chat_id}")
def put_chat(chat_id: str, body: ChatIn, user: User = Depends(current_user), db=Depends(get_db)):
    """Create the chat with this id, or update its title / case."""
    if not is_uuid(chat_id):
        raise HTTPException(422, "chat id must be a UUID")
    if body.case_id:
        get_case(db, user, body.case_id)
    return db.upsert(user.token, "chats", {"id": chat_id, "title": body.title, "case_id": body.case_id,
                                            "updated_at": now_iso()})


@app.patch("/chats/{chat_id}")
def update_chat(chat_id: str, body: ChatUpdate, user: User = Depends(current_user), db=Depends(get_db)):
    get_chat(db, user, chat_id)
    values = {k: getattr(body, k) for k in body.model_fields_set}
    if not values:
        raise HTTPException(422, "nothing to change")
    if values.get("case_id"):
        get_case(db, user, values["case_id"])
    return db.update(user.token, "chats", {"id": chat_id}, values)[0]


@app.delete("/chats/{chat_id}")
def delete_chat(chat_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    get_chat(db, user, chat_id)
    db.delete(user.token, "chats", {"id": chat_id})       # its messages go with it
    audit(db, user, "chat_deleted", None, chat_id)
    return {"ok": True}


@app.delete("/sync")
def delete_everything(user: User = Depends(current_user), db=Depends(get_db)):
    """"Delete all my data": every chat and case of this lawyer (the account itself stays)."""
    for chat in db.select_all(user.token, "chats", columns="id"):
        db.delete(user.token, "chats", {"id": chat["id"]})
    for case in db.select_all(user.token, "cases", columns="id"):
        db.delete(user.token, "cases", {"id": case["id"]})
    audit(db, user, "all_deleted")
    return {"ok": True}


# ---------- documents ----------

SIGNATURES = [(b"%PDF", "application/pdf", ".pdf"), (b"\x89PNG", "image/png", ".png"),
              (b"\xff\xd8\xff", "image/jpeg", ".jpg"), (b"II*\x00", "image/tiff", ".tif"),
              (b"MM\x00*", "image/tiff", ".tif")]


def file_kind(data):
    """The real type from the first bytes, not what the browser says."""
    for start, content_type, ext in SIGNATURES:
        if data.startswith(start):
            return content_type, ext
    return None, None


@app.post("/cases/{case_id}/documents")
def upload_document(case_id: str, file: UploadFile = File(...),
                    user: User = Depends(current_user), db=Depends(get_db)):
    get_case(db, user, case_id)
    data = file.file.read(config.MAX_FILE_BYTES + 1)
    if len(data) > config.MAX_FILE_BYTES:
        raise HTTPException(413, "file is over 20 MB")
    content_type, ext = file_kind(data)
    if content_type not in config.FILE_TYPES:
        raise HTTPException(415, "only PDF, PNG, JPEG or TIFF")

    doc_id = str(uuid.uuid4())
    path = f"{user.id}/{case_id}/{doc_id}{ext}"   # ASCII path; the real name is kept in the table
    db.upload(user.token, path, data, content_type)
    document = db.insert(user.token, "documents", {
        "id": doc_id, "case_id": case_id, "file_name": (file.filename or "file")[:255],
        "file_path": path, "content_type": content_type,
    })
    audit(db, user, "document_uploaded", case_id, doc_id)
    return document


@app.get("/cases/{case_id}/documents")
def list_documents(case_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    get_case(db, user, case_id)
    return db.select(user.token, "documents", {"case_id": case_id}, order="created_at.asc",
                     columns="id,case_id,file_name,content_type,status,created_at")


@app.get("/documents/{doc_id}")
def read_document(doc_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    rows = db.select(user.token, "documents", {"id": doc_id})
    if not rows:
        raise HTTPException(404, "no such document")
    return rows[0]


@app.post("/documents/{doc_id}/ocr")
def ocr_document(doc_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    document = read_document(doc_id, user, db)
    data = db.download(user.token, document["file_path"])
    try:
        text = models.get_ocr()(data, document["file_name"])   # unsure words come back inside [[ ]]
    except OcrNotReady:
        raise
    except Exception:
        db.update(user.token, "documents", {"id": doc_id}, {"status": "ocr_failed"})
        audit(db, user, "ocr_failed", document["case_id"], doc_id)
        raise HTTPException(500, "OCR failed on this file")
    updated = db.update(user.token, "documents", {"id": doc_id}, {"status": "ocr_done", "text": text})[0]
    audit(db, user, "ocr_done", document["case_id"], doc_id)
    return updated


# ---------- asking ----------

def masked_turns(turns, parties, mapping):
    """Earlier turns masked with the same tokens as the question.
    A turn that still has a name or number after masking is left out, never sent."""
    out = []
    for turn in turns:
        text, mapping = mask(turn["content"], parties=parties, mapping=mapping)
        if find_leaks([{"content": text}], parties):
            continue
        out.append({"role": turn["role"], "content": text})
    while out and out[0]["role"] != "user":   # start with a question
        out.pop(0)
    return out, mapping


def run_answer(question, parties, history=(), documents=""):
    """Mask, search, ask Qwen, unmask. Only masked text leaves the server."""
    engine = models.get_engine()
    generate = models.get_generate()
    masked_question, mapping = mask(question, parties=parties)
    if find_leaks([{"content": masked_question}], parties):
        raise LeakError("not sent: the question still has a party name. Remove it or add it to the case parties.")
    masked_documents = ""
    if documents:
        masked_documents, mapping = mask(documents, parties=parties, mapping=mapping)
    turns, mapping = masked_turns(history, parties, mapping)
    result = rag.answer(engine, masked_question, generate, turns, masked_documents,
                        rewrite=config.USE_QUERY_REWRITE)
    result["answer"] = unmask(result["answer"], mapping)
    return result


def read_upload(file):
    data = file.file.read(config.MAX_FILE_BYTES + 1)
    if len(data) > config.MAX_FILE_BYTES:
        raise HTTPException(413, f"{file.filename}: file is over 20 MB")
    return data


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20000)


class AskPayload(BaseModel):
    """What the web app sends (frontend/README.md, "RAG contract")."""
    question: str = Field(default="", max_length=config.MAX_QUESTION_CHARS)
    tool: Literal["upload", "ocr", "memo", "laws", "case"] | None = None
    lang: Literal["ar", "en"] = "ar"
    case_id: str | None = Field(default=None, max_length=100)
    history: list[Turn] = Field(default_factory=list, max_length=24)
    ocr_text: str | None = Field(default=None, max_length=200000)
    parties: list[str] = Field(default_factory=list, max_length=50)
    chat_id: str | None = Field(default=None, max_length=100)     # signed in: save this turn in that chat
    chat_title: str = Field(default="", max_length=300)
    regenerate: bool = False                                        # a new answer replaces the chat's last one
    file_names: list[str] = Field(default_factory=list, max_length=10)


def save_turn(db, user, p, question, result):
    """The question and the answer, in the lawyer's chat. Never fails the answer: returns False instead."""
    if not (user and p.chat_id and is_uuid(p.chat_id)):
        return False
    try:
        case_id = p.case_id if p.case_id and is_uuid(p.case_id) and db.select(user.token, "cases", {"id": p.case_id}) else None
        db.upsert(user.token, "chats", {"id": p.chat_id, "title": p.chat_title or question[:60],
                                        "case_id": case_id, "updated_at": now_iso()})
        rows = []
        if p.regenerate:
            last = db.select(user.token, "messages", {"chat_id": p.chat_id}, order="id.desc", limit=1)
            if last and last[0]["role"] == "assistant":
                db.delete(user.token, "messages", {"id": last[0]["id"]})
        else:
            rows.append({"chat_id": p.chat_id, "role": "user", "content": p.question,
                         "meta": {"tool": p.tool, "files": p.file_names}})
        rows.append({"chat_id": p.chat_id, "role": "assistant", "content": result["answer"], "sources": result["sources"],
                     "meta": {"warnings": result["warnings"], "rewrites": result["rewrites"],
                              "not_found": result["not_found"]}})
        db.insert_many(user.token, "messages", rows)
        return True
    except SupabaseError:
        return False


TOOL_QUESTIONS = {
    "memo": "راجع المذكرة المرفقة نظاميًا: هل المواد التي تستند إليها صحيحة وسارية؟ وما الملاحظات عليها؟",
    "case": "حلّل وثائق القضية المرفقة: ما المسائل النظامية فيها؟ وما المواد التي تحكمها؟",
}


@app.post("/ask")
def ask_app(payload: str = Form(...), files: list[UploadFile] = File(default=[]),
            user: User | None = Depends(optional_user), db=Depends(get_db)):
    try:
        p = AskPayload.model_validate_json(payload)
    except ValidationError as error:
        raise HTTPException(422, f"bad payload: {error.errors()[0]['msg']}")
    if len(files) > config.MAX_ASK_FILES:
        raise HTTPException(422, f"at most {config.MAX_ASK_FILES} files")

    texts, notes = [], []
    if p.ocr_text:
        texts.append(p.ocr_text)
    for file in files:
        data = read_upload(file)
        try:
            text = models.get_ocr()(data, file.filename or "")
        except OcrNotReady:
            notes.append(f"لم أقرأ الملف {file.filename}: قراءة الصور الممسوحة (OCR) غير مفعلة بعد")
            continue
        except Exception:
            notes.append(f"لم أقرأ الملف {file.filename}: نوعه غير مدعوم أو الملف تالف")
            continue
        if text.strip():
            texts.append(f"[{file.filename}]\n{text.strip()}")

    question = p.question.strip()
    if p.tool == "ocr" and not question and (files or p.ocr_text):
        # "extract the text": the lawyer gets the text itself; a question about it goes on to the model
        answer = "\n\n".join(texts) or "لم أجد نصًا في الملف. جرّب صورة أوضح أو بدقة أعلى."
        result = {"answer": answer, "sources": [], "warnings": notes, "rewrites": [], "not_found": False}
        result["saved"] = save_turn(db, user, p, "استخراج النص من " + "، ".join(f.filename or "الملف" for f in files), result)
        if user:
            audit(db, user, "ocr", None, f"files={len(files)} chars={len(answer)}")
        return result
    if p.tool in TOOL_QUESTIONS and texts:
        question = f"{TOOL_QUESTIONS[p.tool]}\n{question}".strip()
    elif not question and texts:
        question = "لخّص الوثائق المرفقة وبيّن المسائل النظامية فيها والمواد التي تحكمها."
    if len(question) < 2:
        raise HTTPException(422, "write a question or attach a document")

    try:
        result = run_answer(question, p.parties, [t.model_dump() for t in p.history], "\n\n".join(texts))
    except LeakError as error:
        raise HTTPException(422, str(error))
    result["warnings"] = notes + result["warnings"]
    result["saved"] = save_turn(db, user, p, question, result)
    if user:
        audit(db, user, "ask", None, f"tool={p.tool} files={len(files)} sources={len(result['sources'])}")
    return result


@app.post("/ocr")
def ocr_app(file: UploadFile = File(...), user: User | None = Depends(optional_user), db=Depends(get_db)):
    """The web app's OCR call: one file -> {"text"}. Unsure words come back inside [[ ]]."""
    data = read_upload(file)
    try:
        text = models.get_ocr()(data, file.filename or "")
    except ValueError as error:
        raise HTTPException(415, str(error))
    if user:
        audit(db, user, "ocr", None, f"chars={len(text)}")
    return {"text": text}


# ---------- memos ----------

NAME = r"^[^0-9٠-٩<>{}\[\]@#$%^*=+|\~`]*$"   # names have no digits or symbols


class MemoParty(BaseModel):
    role: str = Field(min_length=1, max_length=60, pattern=NAME)
    name: str = Field(min_length=1, max_length=200, pattern=NAME)
    id: str = Field(default="", pattern=r"^(\d{10})?$")   # national ID, iqama or commercial register
    address: str = Field(default="", max_length=300)
    agent: str = Field(default="", max_length=200, pattern=NAME)


class MemoJudgment(BaseModel):
    number: str = Field(default="", pattern=r"^\d{0,20}$")
    date: str = Field(default="", pattern=r"^(1[34]\d\d/(0?[1-9]|1[0-2])/(0?[1-9]|[12]\d|30))?$")   # Hijri
    court: str = Field(default="", max_length=200)


class MemoJoinder(BaseModel):
    name: str = Field(default="", max_length=200, pattern=NAME)
    address: str = Field(default="", max_length=300)


class MemoCase(BaseModel):
    court: str = Field(default="", max_length=200)
    circuit: str = Field(default="", max_length=200)
    case_number: str = Field(default="", pattern=r"^\d{0,20}$")
    parties: list[MemoParty] = Field(default_factory=list, max_length=10)
    judgment: MemoJudgment = Field(default_factory=MemoJudgment)
    joinder: MemoJoinder | None = None
    facts: str = Field(min_length=20, max_length=8000)
    points: str = Field(default="", max_length=4000)
    requests: list[str] = Field(default_factory=list, max_length=15)
    lawyer: str = Field(default="", max_length=200, pattern=NAME)
    filing_date: str = Field(default="", max_length=40)
    delivered_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    commercial: bool = False
    urgent: bool = False


class MemoRequest(BaseModel):
    memo_type: str = Field(max_length=40)
    case: MemoCase


@app.get("/memos/types")
def memo_types():
    return memos.types()


@app.post("/memos/draft")
def draft_memo(body: MemoRequest, user: User | None = Depends(optional_user), db=Depends(get_db)):
    """Draft a memo part by part; names and numbers are filled here and never sent to the model.
    Returns the sections, the checker's problems and warnings, and the Word file (base64)."""
    if body.memo_type not in {t["key"] for t in memos.types()}:
        raise HTTPException(422, "unknown memo type")
    case = body.case.model_dump()
    case["requests"] = [r.strip() for r in case["requests"] if r.strip()]
    try:
        result = memos.draft(body.memo_type, case)
    except LeakError as error:
        raise HTTPException(422, str(error))
    if user:
        audit(db, user, "memo_draft", None, body.memo_type)
    return result


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=config.MAX_QUESTION_CHARS)


@app.post("/cases/{case_id}/ask")
def ask(case_id: str, body: Question, user: User = Depends(current_user), db=Depends(get_db)):
    """Ask inside a saved case: the case chat is the memory, the case parties are masked."""
    case = get_case(db, user, case_id)
    past = db.select(user.token, "messages", {"case_id": case_id}, order="id.desc",
                     limit=config.HISTORY_TURNS, columns="role,content")[::-1]
    try:
        result = run_answer(body.question, case["parties"], past)
    except LeakError as error:
        audit(db, user, "ask_blocked", case_id, "personal data left after masking")
        raise HTTPException(422, str(error))

    db.insert(user.token, "messages", {"case_id": case_id, "role": "user", "content": body.question})
    db.insert(user.token, "messages", {"case_id": case_id, "role": "assistant", "content": result["answer"],
                                       "sources": result["sources"]})
    audit(db, user, "ask", case_id, f"sources={len(result['sources'])} not_found={result['not_found']}")
    return result


@app.get("/cases/{case_id}/messages")
def list_messages(case_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    get_case(db, user, case_id)
    return db.select(user.token, "messages", {"case_id": case_id}, order="id.asc")


# ---------- deadlines and reminders ----------

class Deadline(BaseModel):
    start_date: str = Field(min_length=6, max_length=40)    # Gregorian or Hijri, like hijri.to_date
    court: Literal["commercial", "insurance"] = "commercial"
    case_type: str = Field(default="normal", max_length=40)
    abroad: bool = False


class EventUpdate(BaseModel):
    approved: bool | None = None
    done: bool | None = None
    date: dt.date | None = None


@app.post("/cases/{case_id}/deadlines")
def add_deadline(case_id: str, body: Deadline, user: User = Depends(current_user), db=Depends(get_db)):
    case = get_case(db, user, case_id)
    if (body.court, body.case_type) not in RULES:
        raise HTTPException(422, f"no rule for court={body.court}, case_type={body.case_type}")
    try:
        event = appeal_event(case["title"], body.start_date, court=body.court,
                             case_type=body.case_type, abroad=body.abroad)
    except ValueError as error:
        raise HTTPException(422, f"bad start_date: {error}")
    row = db.insert(user.token, "events", {"case_id": case_id, "title": event["title"], "date": event["date"],
                                           "approved": False, "sources": event["sources"]})
    audit(db, user, "deadline_added", case_id, row["id"])
    return {**row, "warning": "not approved: check the start date from the deed, then approve it"}


@app.patch("/events/{event_id}")
def update_event(event_id: str, body: EventUpdate, user: User = Depends(current_user), db=Depends(get_db)):
    values = body.model_dump(exclude_none=True, mode="json")
    if not values:
        raise HTTPException(422, "nothing to change")
    rows = db.update(user.token, "events", {"id": event_id}, values)
    if not rows:
        raise HTTPException(404, "no such event")
    audit(db, user, "event_updated", rows[0]["case_id"], ",".join(sorted(values)))
    return rows[0]


@app.get("/reminders")
def reminders(today: dt.date | None = None, user: User = Depends(current_user), db=Depends(get_db)):
    events = db.select(user.token, "events", {"done": "false"})
    found = due_reminders(events, (today or dt.date.today()).isoformat())
    by_title = {}
    for event in events:
        by_title.setdefault((event["title"], event["date"]), event)
    for reminder in found:
        event = by_title.get((reminder["title"], reminder["date"]))
        if event:
            reminder["event_id"], reminder["case_id"] = event["id"], event["case_id"]
    return found


@app.get("/cases/{case_id}/audit")
def case_audit(case_id: str, user: User = Depends(current_user), db=Depends(get_db)):
    get_case(db, user, case_id)
    return db.select(user.token, "audit_log", {"case_id": case_id}, order="id.asc")


@app.get("/health")
def health():
    return {"ok": True, "models": models.status()}
