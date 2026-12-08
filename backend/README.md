# Muin backend (FastAPI + Supabase + deep.sa + Kraken)

| Need | Where |
|---|---|
| Users, login | Supabase Auth (email + password), `profiles` table |
| Database | Supabase Postgres: `cases`, `documents`, `messages`, `events`, `audit_log` ([schema.sql](schema.sql)) |
| Search (RAG) | [app/engine.py](app/engine.py): the RAG notebook's search, BM25 + alEmbedding (deep.sa), exact article lookup and search inside a named law, merged with RRF. Repealed articles are never returned, and warnings flag them when a document cites one |
| Answers | Qwen on deep.sa, with the notebook's prompt. Names, IDs, phones, IBANs are masked before anything leaves the server and put back after |
| OCR | [app/ocr.py](app/ocr.py): PDF text, Word, txt read directly; scans (images, PDF pages without text) with Kraken. Unsure words come back inside `[[ ]]` |
| Memory | `messages`: the chat of each saved case; the web app also sends its recent turns with each question |
| Files | Supabase Storage, private bucket `case-files`, each lawyer only in their own folder |
| Security | Row Level Security on every table; the backend uses the lawyer's token, never `service_role`. `/ask` needs a login unless `ALLOW_GUESTS=true` |

## Run it locally

```powershell
cd backend
pip install -r requirements.txt
copy .env.example .env      # then fill it in (already done on this machine, except DEEPSA_API_KEY)
uvicorn app.main:app --reload
```

http://127.0.0.1:8000/docs lists every endpoint, http://127.0.0.1:8000/health shows what is ready.

### What goes in `.env`

| Setting | Value |
|---|---|
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | Supabase → Project Settings → API (anon key only) |
| `MUIN_BOE_PATH`, `MUIN_MOJ_PATH` | `data/boe.jsonl`, `data/moj.csv` (in the repo) |
| `DEEPSA_API_KEY` | the notebook's deep.sa key. Without it: search is BM25 only and `/ask` answers 503 |
| `KRAKEN_MODEL` | `models/arabic_best.mlmodel` (Kraken's public printed-Arabic model, OpenITI). Put your own trained model's path here when it is ready |

### Search vectors (alEmbedding)

The search needs one alEmbedding vector per law chunk, kept in `data/deepsa_embeddings.npy` + `data/deepsa_embeddings_keys.json`.

- Fastest: copy those two files from the notebook's Drive folder `o/rag/` into `backend/data/`.
- Or make them (about 670 deep.sa calls, run once, resumes if stopped): `python -m app.build_index`

Until then the search runs on BM25 alone (`/health` shows `embedded_chunks`).

## Endpoints

| | |
|---|---|
| `POST /ask` | the web app's question: `payload` (JSON) + attached `files` → `{answer, sources, warnings, rewrites, not_found}` |
| `POST /ocr` | one file → `{text}` |
| `POST /auth/signup` `/auth/login` `/auth/refresh` `/auth/logout`, `GET /me` | login |
| `POST/GET /cases`, `GET/PATCH /cases/{id}` | saved cases, with the party names to mask |
| `POST /cases/{id}/ask`, `GET /cases/{id}/messages` | ask inside a case (its chat is the memory) |
| `POST/GET /cases/{id}/documents`, `POST /documents/{id}/ocr` | case files and their OCR |
| `POST /cases/{id}/deadlines`, `PATCH /events/{id}`, `GET /reminders` | appeal deadline (unapproved until the lawyer checks it), reminders |
| `GET /cases/{id}/audit` | what happened in the case (append only) |

## Tests

```powershell
pip install pytest hypothesis
python -m pytest tests muin_tools -q
python -m live_test        # against the real Supabase project, asks for your email and password
```

`muin_tools/tests/test_memo_export.py` has 2 tests that fail on Windows (they need LibreOffice); they pass on Linux.

## Hosting

See [../docs/AZURE.md](../docs/AZURE.md).
