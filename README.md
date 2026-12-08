# معين (Mu'een)

Mu'een is a legal assistant for Saudi laws. You ask a question in Arabic or English, and it answers from the
official BOE and MOJ articles, shows which articles it used, and warns you when an article has been repealed.
You can attach documents (scans too), keep your cases, and come back to your chats from any device.

| Folder | What's inside |
|---|---|
| [frontend/](frontend/) | The website (Next.js, Arabic and English) |
| [backend/](backend/) | The API: accounts (Supabase), search and answers (deep.sa), OCR (Kraken), cases, deadlines and memos |
| [backend/muin_tools/](backend/muin_tools/) | Small helpers the API uses: masking names, deadlines, Hijri dates |
| [ocr_service/](ocr_service/) | The OCR on a private Hugging Face Space (free GPU), which the hosted API sends scans to |
| [docs/AZURE.md](docs/AZURE.md) | How the site is hosted on Azure |

## Running it locally

Backend, in one terminal:

```powershell
cd backend
pip install -r requirements.txt
copy .env.example .env      # then fill in the keys
uvicorn app.main:app --reload
```

Website, in another:

```powershell
cd frontend
npm install
npm run dev
```

Then open http://localhost:3000. More details are in each folder's README.
