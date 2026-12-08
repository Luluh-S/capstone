# معين — Mu'een (Frontend)

The web interface for Mu'een, a legal assistant for Saudi laws. Built with Next.js 15, React 19 and TypeScript, with no UI libraries: plain CSS plus a small spring-physics helper for the motion.

- Arabic (RTL) and English (LTR), switched from the top bar or from Settings.
- Font: **Guesswhat** for Arabic. It covers Arabic letters only, so Latin letters and digits fall back to IBM Plex Sans Arabic.
- The screens match the Figma file: landing, welcome popup, sign in, chat, Ask Bar tools, account menu, and settings.

## Run it

```bash
npm install
npm run dev        # http://localhost:3000
npm run build      # production build
```

With no backend connected, the app runs in **demo mode** and answers with sample responses (no note is shown in the UI).

## Connect the backends

Copy `.env.example` to `.env.local` and fill in:

```
NEXT_PUBLIC_RAG_URL=http://localhost:8000     # the RAG server
NEXT_PUBLIC_OCR_URL=http://localhost:8001     # the OCR service (when ready)
```

Restart `npm run dev` after changing these. All backend calls are in **`lib/api.ts`**, the only file that talks to the servers.

---

## RAG contract

### Request

`POST {NEXT_PUBLIC_RAG_URL}/ask`, sent as `multipart/form-data`.

| field | type | notes |
|---|---|---|
| `payload` | JSON string | see below |
| `files` | 0..n files | documents attached in the Ask Bar (PDF, Word, images, txt) |

`payload`:

```json
{
  "question": "التعويض عن إنهاء عقد العمل لسبب غير مشروع",
  "tool": null,
  "lang": "ar",
  "case_id": "abc123",
  "history": [{ "role": "user", "content": "…" }, { "role": "assistant", "content": "…" }],
  "ocr_text": "…"
}
```

- `tool` is the Ask Bar tool the user picked. It is one of `null | "upload" | "ocr" | "memo" | "laws" | "case"`:
  - `memo` means memorandum review (the notebook's memo cell).
  - `case` means analyze the case documents.
- `ocr_text` is only present when the OCR service is connected and the user attached scans.

### Response (JSON)

```json
{
  "answer": "إذا أنهى صاحب العمل العقد لسبب غير مشروع … [1]",
  "sources": [
    {
      "n": 1,
      "source": "BOE",
      "law": "نظام العمل",
      "article": "المادة السابعة والسبعون",
      "status": "معدلة",
      "url": "https://…",
      "text": "نص المادة…",
      "score": 0.94
    }
  ],
  "warnings": ["المادة (12) من نظام …: ملغاة"],
  "rewrites": ["إنهاء عقد العمل لسبب غير مشروع"],
  "not_found": false
}
```

What each field does in the interface:

- **`answer`**:
  - `[n]` becomes a clickable citation linked to `sources[n]`.
  - Simple markdown works: `#` headings, `-` bullets, `1.` lists, and `**bold**`.
- **`sources[].status`** sets the badge colour:
  - سارية = green
  - معدلة = amber
  - ملغاة = red
- **`warnings`** appear in an amber box. Use them for `repealed_mentions()`.
- **`rewrites`** only feed the "Searched N articles · M rewrites" line.
- **`not_found`**: when it is true, or when `answer` equals `لم أجد نصًا نظاميًا يجيب عن هذا السؤال.`, the UI shows a friendly empty state.

The frontend also accepts the notebook's raw output: `{"answer": reply, "cited": cite(docs)}`. `cite()` returns lines like `[1] (BOE) law - article (status) url`, and `normalize()` in `lib/api.ts` parses them into `sources`. So the quickest server is just:

```python
# rag_server.py — run inside the notebook environment after the RAG cells (pip install fastapi uvicorn python-multipart)
import json
from fastapi import FastAPI, Form, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.post("/ask")
async def ask(payload: str = Form(...), files: list[UploadFile] = File(default=[])):
    p = json.loads(payload)
    docs = retrieve(p["question"])
    reply = generate(p["question"], docs)
    sources = [{"n": n, "source": a["source"], "law": a["law"], "article": a["article"], "status": a["status"],
                "url": a["url"], "text": a["text"][:1500], "score": round(d["score"], 3)}
               for n, (doc, d) in enumerate(docs.items(), 1) for a in [articles.loc[doc]]]
    return {"answer": reply, "sources": sources, "warnings": repealed_mentions(p["question"]),
            "rewrites": list(rewrite_query(p["question"])) if USE_QUERY_REWRITE else [], "not_found": reply.strip() == NOT_FOUND}
```

`uvicorn rag_server:app --port 8000`. On Colab, expose it with a tunnel such as `cloudflared` or `ngrok`, and put that URL in `NEXT_PUBLIC_RAG_URL`.

---

## OCR

The OCR service is in `../backend` (see `../README.md` for how to start it). With `NEXT_PUBLIC_OCR_URL` set, the
"استخراج النص (OCR)" tool opens a picker for images and PDFs.

`POST {NEXT_PUBLIC_OCR_URL}/ocr/stream`, sent as `multipart/form-data` with one field, `file` (an image or a scanned
PDF). It answers with one JSON object per line:

```json
{ "event": "page", "page": 1, "pages": 2 }
{ "event": "correcting", "word": 3, "words": 6 }
{ "event": "done", "text": "النص كما قرأه OCR…", "corrected": "النص بعد التصحيح…", "changes": [{ "page": 1, "from": "صضرف", "to": "صرف" }],
  "correction": { "status": "done", "checked": 6 }, "pages": [{ "page": 1, "text": "…", "lines": 29, "unread_lines": 0 }], "seconds": 14.0 }
```

or `{ "event": "error", "code": "…", "message": "…" }`. `POST /ocr` takes the same upload and answers the content of
the `done` line in one piece, without progress. `text` is always the OCR's own reading; `corrected` and `changes`
come from a local language model that checks doubtful words (`?correct=0` switches it off). When that model cannot
run, `correction.status` is `skipped` and there is no `corrected`.

Where it plugs in:

- **`lib/api.ts` → `runOCR()`** sends the file and reports each page. Change only this function if the API changes.
- **`components/MueenApp.tsx` → `run()`**:
  - Before asking the RAG, it runs OCR on every attached image, and on PDFs when the "OCR" tool is picked.
  - It then sends the joined text to the RAG as `payload.ocr_text`, and keeps it on the answer (`message.ocr`).
  - With the OCR tool and no RAG server (demo mode), the extracted text is the whole answer.
- **`components/Messages.tsx` → `OcrText`** shows the text: right-to-left, editable, with a copy button. When words
  were corrected it shows the corrected text and the list of changed words; a button shows the OCR's own text
  (read-only) without touching what the user has typed.

## Project layout

```
app/            layout.tsx (fonts, RTL), page.tsx, globals.css (all styles and design tokens)
components/
  MueenApp.tsx  app state wiring: send / stop / regenerate, cases, files, drag-and-drop
  Sidebar.tsx   cases (folders → chats + files), recent chats, search, account menu
  Stage.tsx     top bar, mouse-following mist, hero, thread, FLIP Ask Bar transition
  AskBar.tsx    input, tools menu, file chips, dictation, send/stop
  Messages.tsx  user bubble, RAG steps, streamed answer, citations, source cards
  SourceDrawer.tsx  the article panel
  Dialogs.tsx   welcome/sign-in, settings, case, rename, move, file preview
  ui.tsx        toasts, confirm, popover menus, tooltips, Dialog shell
lib/
  api.ts        ← backend calls (RAG + OCR)
  mock.ts       demo answers
  store.tsx     state (saved in localStorage), i18n access
  files.ts      file blobs in IndexedDB
  i18n.ts       Arabic and English strings
  motion.ts     spring easing + FLIP
public/fonts/Guesswhat-Exceptional.otf, public/logo.png
```

## Notes

- **Accounts are UI only for now.** Sign in, sign up and change password validate the form, but nothing is sent anywhere and **no password is stored**. Connect them to the real auth API when there is one.
- **Data lives in the browser** for now: cases and chats in `localStorage`, files in IndexedDB.
- **Motion respects `prefers-reduced-motion`.**
