# معين — Mu'een

A legal assistant for Saudi laws: it answers from the BOE and MOJ articles, cites each one, warns about repealed articles,
reads attached documents (OCR for scans), and keeps each lawyer's cases private.

| Folder | What it is |
|---|---|
| [frontend/](frontend/) | the website (Next.js, Arabic RTL / English) |
| [backend/](backend/) | the API: login (Supabase), RAG search + Qwen answers (deep.sa), OCR (Kraken), cases, deadlines |
| [backend/muin_tools/](backend/muin_tools/) | the shared tools: masking, citations check, deadlines, Hijri dates, memos |
| [docs/AZURE.md](docs/AZURE.md) | how to host it on Azure for Students |
| `*.ipynb` | the research notebooks (search evaluation) |

## Run it on your computer

Two terminals:

```powershell
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload            # http://localhost:8000
```

```powershell
cd frontend
npm install
npm run dev                              # http://localhost:3000
```

The frontend calls the backend at `NEXT_PUBLIC_RAG_URL` (in `frontend/.env.local`). Put the deep.sa key in
`backend/.env` (`DEEPSA_API_KEY`) for answers; see [backend/README.md](backend/README.md).
