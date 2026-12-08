# معين (Mu'een)

Mu'een is a legal assistant for Saudi laws. You ask a question in Arabic or English, and it answers from the
official BOE and MOJ articles, shows which articles it used, and warns you when an article has been repealed.
You can attach documents (scans too), keep your cases, and come back to your chats from any device.

| Folder | What's inside |
|---|---|
| [frontend/](frontend/) | The website (Next.js, Arabic and English) |
| [backend/](backend/) | The API: accounts (Supabase), search and answers (deep.sa), OCR (Kraken), cases and deadlines |
| [backend/muin_tools/](backend/muin_tools/) | Small helpers the API uses: masking names, deadlines, Hijri dates |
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

## Local trained Arabic OCR integration

[capstone_web/](capstone_web/README.md) contains the separately tested local OCR interface and API, with page segmentation, editable original text and optional ASL correction. It preserves the existing application above; it does not replace the deployed backend or connect its RAG service. Model weights, datasets and run artifacts are not included. See the local setup requirements before starting it.
