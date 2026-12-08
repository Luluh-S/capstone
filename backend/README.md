# Mu'een backend

A FastAPI app. Accounts and data are in Supabase, search and answers use deep.sa, and scanned files are read
with Kraken.

| Part | How it works |
|---|---|
| Accounts | Supabase Auth with email confirmation. Sign up, sign in, password reset and password change all go through the API |
| Database | Supabase Postgres: `profiles`, `cases`, `chats`, `messages`, `documents`, `events`, `audit_log` ([schema.sql](schema.sql), then [migrations/](migrations/)) |
| Search | [app/engine.py](app/engine.py): BM25 + alEmbedding merged with RRF, the same setup as our RAG notebook. Repealed articles are never used as sources |
| Answers | Qwen on deep.sa. Greetings and off-topic messages get a short reply without searching. Names, IDs, phone numbers and IBANs are masked before anything is sent |
| Files | PDF, Word and txt are read directly; scans go through Kraken ([app/ocr.py](app/ocr.py)), here or on the OCR Space when `OCR_URL` is set ([../ocr_service](../ocr_service/README.md)) |
| Memos | [muin_tools](muin_tools/README.md) drafts a memo, checks it (citations, repealed articles, deadlines) and exports it to Word, and [app/memo_pdf.py](app/memo_pdf.py) makes the PDF (the site font in [fonts/](fonts/), no LibreOffice needed) |
| Privacy | Row Level Security on every table. The API uses the signed-in user's token, never the `service_role` key |

## Running it

```powershell
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

http://127.0.0.1:8000/docs lists the endpoints, and http://127.0.0.1:8000/health shows what's ready.

### `.env`

| Setting | What to put |
|---|---|
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | Supabase → Project Settings → API (the anon key) |
| `MUIN_BOE_PATH`, `MUIN_MOJ_PATH` | `data/boe.jsonl` and `data/moj.csv` |
| `DEEPSA_API_KEY` | The deep.sa key. Without it there are no answers and search is BM25 only |
| `KRAKEN_MODEL` | `models/arabic_best.mlmodel` |
| `ALLOW_GUESTS` | `true` lets people ask without signing in |
| `OCR_URL`, `OCR_TOKEN` | Optional. The OCR Space id (`luluh1234/muin-ocr`) and a Hugging Face **Read** token. Leave empty to run Kraken here |
| `ANTHROPIC_API_KEY` | Optional. Backup reader for scans: Claude Sonnet 5.5 reads a scan when Kraken fails, finds no text, or is unsure of most words. The image is sent as is (it can't be masked first). Leave empty for no backup |

### Search vectors

alEmbedding needs a vector for every law passage. They're saved in `data/deepsa_embeddings.npy` and
`data/deepsa_embeddings_keys.json`. If the laws change, run:

```powershell
python -m app.build_index
```

It only embeds what's missing, and if deep.sa stops it halfway you can run it again to continue.

## Endpoints

| | |
|---|---|
| `POST /ask` | A question from the website, with any attached files |
| `POST /auth/signup`, `/auth/login`, `/auth/refresh`, `/auth/logout` | Signing in and out |
| `POST /auth/resend`, `/auth/recover`, `/auth/password`, `PATCH /me` | Resend confirmation, forgot password, change password, change name |
| `GET /sync`, `PUT/PATCH/DELETE /chats/{id}`, `POST/PATCH/DELETE /cases/{id}` | The user's chats and cases |
| `POST /ocr`, `/cases/{id}/documents` | Reading files |
| `POST /cases/{id}/deadlines`, `GET /reminders` | Appeal deadlines and reminders |
| `GET /memos/types`, `POST /memos/draft` | Draft a memo with muin_tools: the parts, the check, and the Word and PDF files |

## Tests

```powershell
pip install pytest hypothesis
python -m pytest tests muin_tools -q
```

`python -m live_test` runs a full check against the real Supabase project (it asks for your email and password).

`muin_tools/tests/test_memo_export.py` has 2 tests that fail on Windows because they need LibreOffice. They pass on Linux.

## Hosting

See [../docs/AZURE.md](../docs/AZURE.md).
