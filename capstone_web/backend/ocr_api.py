"""Local OCR service for the Mu'een web app (capstone_web/frontend).

    POST /ocr          multipart/form-data, file=<image or PDF>  ->  {"text", "pages", "corrected", "changes", "correction", "seconds"}
    POST /ocr/stream   the same upload; answers with one JSON object per line while it works:
                       {"event": "page", "page": 2, "pages": 3} before each page,
                       {"event": "correcting", "word": 4, "words": 11} while the words are checked,
                       then {"event": "done", ...the /ocr answer} or {"event": "error", "status", "code", "message"}
    GET  /health       {"status": "ok", "model", "limits", "correction"} once the model is loaded
    Both POSTs take ?correct=1 or ?correct=0; without it the measured default of the correction notebook is used.

"text" is what my exported line model read, through the page reader of ocr_training/Arabic_Page_OCR.ipynb
(page_reader.py). "corrected" is that text after the word corrector of ocr_training/Arabic_OCR_Correction.ipynb
(corrector.py): a local Arabic language model may replace a non-word by a look-alike word; "changes" lists every
replaced word. The language model does not see the picture. Nothing is sent anywhere and nothing is stored: an upload
lives in memory (or a temporary file) for one request.

The page reader (4 GB) and the language model (ASL-4B, 3 GB) are never in memory together: the reader runs in a process of
its own, which is ended before the language model starts and started again afterwards.

Start it with:  .venv/bin/python capstone_web/backend/ocr_api.py     (or capstone_web/run.py start)
"""
import page_reader                     # first: it checks the drive and makes the packages on it importable

import asyncio, io, json, logging, multiprocessing, shutil, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import aclosing, asynccontextmanager

import pypdfium2
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from PIL import Image
from starlette.datastructures import UploadFile
from starlette.middleware.trustedhost import TrustedHostMiddleware

try:
    import corrector                   # needs the files of the correction notebook's run on the drive
except Exception:                      # without them the OCR works as before and nothing is corrected
    corrector = None

HOST, PORT = "127.0.0.1", 8001         # this computer only
WEB_ORIGINS = ["http://127.0.0.1:3000", "http://localhost:3000"]   # the web app (npm run dev / npm run start)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024    # the web app's own limit (frontend/lib/files.ts, MAX_FILE)
MAX_PAGES = 10                         # of one PDF; a page takes about 5 s on this CPU
MAX_PAGE_PIXELS = 40_000_000           # one page picture, as uploaded
MAX_WIDTH_TO_HEIGHT = 1.8              # the line detector's memory grows with the page's width: measured peak 3.5 GB for an
                                       # upright page, 4.1 GB for a landscape one (1.41), 4.2 GB at this limit
PDF_DPI = 200                          # an A4 page becomes 1654 x 2339 px, the size of the pages the reader was checked on
MAX_WAITING = 4                        # uploads handled at once (one is read, the others wait); each holds its file in memory
MIN_FREE_DISK_BYTES = 1_000_000_000    # on the internal disk: under memory pressure macOS swaps there until it is full
IMAGE_FORMATS = ["PNG", "JPEG", "WEBP", "TIFF"]   # the only readers Pillow may try on an upload

log = logging.getLogger("ocr_api")
WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr")   # one document at a time, reading and correcting
SLOTS = threading.BoundedSemaphore(MAX_WAITING)
PDFIUM = threading.Lock()              # the PDF library must not be called from two threads at once
READER = None                          # the process that holds the page reader (see reader)
CLOSING = threading.Event()            # the server is stopping: no process is started any more


class Refused(Exception):
    """An upload that is not read, with the reason for the person who sent it."""

    def __init__(self, status, code, message, limit=None):
        self.event = {"event": "error", "status": status, "code": code, "message": message, **({"limit": limit} if limit else {})}


class ClientLeft(Exception):
    """Nobody waits for the answer any more."""


def reader():
    """The process that holds the page reader, started when there is none. The model is loaded once per process."""
    global READER
    if READER is None:
        READER = ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"), initializer=page_reader.start_reader)
    return READER


def release_reader():
    """End the reader process: its memory (about 4 GB after the first page) goes back to the computer at once."""
    global READER
    if READER is not None:
        READER.shutdown(wait=True, cancel_futures=True)
        READER = None


def read_in_reader(source):
    """page_reader.read(source) in the reader process. A reader process that died is replaced once."""
    for last_try in (False, True):
        try:
            return reader().submit(page_reader.read, source, MAX_WIDTH_TO_HEIGHT).result()
        except BrokenProcessPool:
            release_reader()
            if last_try:
                raise


def open_document(data):
    """(number of pages, function page number from 0 -> the page for page_reader.read: the bytes of a picture file, or
    the picture of a PDF page) of an uploaded file. Only the file's header is read here."""
    megapixels = MAX_PAGE_PIXELS // 1_000_000
    if b"%PDF-" in data[:1024]:
        def in_pdf(use):                                       # every call into the PDF library: one at a time, nothing left open
            with PDFIUM:
                pdf = pypdfium2.PdfDocument(data)
                try:
                    return use(pdf)
                finally:
                    pdf.close()

        def render(pdf, number):
            area = pdf[number].get_width() * pdf[number].get_height() / 72 ** 2    # in square inches
            return pdf[number].render(scale=min(PDF_DPI, (MAX_PAGE_PIXELS / area) ** 0.5) / 72).to_pil().convert("RGB")
        try:
            count = in_pdf(len)
        except pypdfium2.PdfiumError:
            raise Refused(422, "unreadable", "The PDF cannot be opened (it is damaged or protected by a password).") from None
        if not 1 <= count <= MAX_PAGES:
            raise Refused(413, "too_many_pages", f"The PDF has {count} pages; at most {MAX_PAGES} are read.", MAX_PAGES)
        return count, lambda number: in_pdf(lambda pdf: render(pdf, number))
    try:
        picture = Image.open(io.BytesIO(data), formats=IMAGE_FORMATS)
        too_large = picture.width * picture.height > MAX_PAGE_PIXELS
        several_pages = getattr(picture, "is_animated", False)
    except Image.DecompressionBombError:
        too_large = True
    except Exception:
        raise Refused(415, "unsupported", "The file is not a PNG, JPEG, WebP or TIFF picture or a PDF.") from None
    if too_large:
        raise Refused(413, "too_large_picture", f"The picture has more than {megapixels} megapixels.", megapixels)
    if picture.format == "TIFF" and several_pages:
        raise Refused(422, "unsupported", "A TIFF with several pages is not read; save it as a PDF.")
    return 1, lambda number: data


def read_document(count, page, cancelled, correct, emit):
    """Read one document, and correct its words when asked: its {"event": "done"}. `emit` gets the events on the way
    ({"event": "page"}, {"event": "correcting"}). ClientLeft when nobody waits for the answer any more."""
    started, pages = time.monotonic(), []
    for number in range(count):
        if cancelled.is_set():
            raise ClientLeft
        if shutil.disk_usage("/").free < MIN_FREE_DISK_BYTES:
            raise Refused(503, "low_disk", "Less than 1 GB is free on this computer's disk; reading is paused to keep it usable.")
        emit({"event": "page", "page": number + 1, "pages": count})
        try:
            source = page(number)
        except Exception:                                      # a PDF page that cannot be drawn
            source = b""
        outcome, lines = read_in_reader(source)
        if outcome == "unreadable":
            raise Refused(422, "unreadable", f"Page {number + 1} of the file cannot be decoded (the file is damaged).")
        if outcome == "too_wide":
            raise Refused(422, "too_wide", f"Page {number + 1} is too wide for the line detector; send one page per picture.")
        pages.append({"page": number + 1, "text": page_reader.page_text(lines), "lines": sum(bool(line.get("text")) for line in lines),
                      "unread_lines": sum("error" in line for line in lines)})
    done = {"event": "done", "text": "\n\n".join(page["text"] for page in pages if page["text"]), "pages": pages, "correction": {"status": "off"}}
    if correct and corrector is None:
        done["correction"] = {"status": "skipped", "reason": "ASL correction is unavailable"}
    elif correct:
        done.update(correct_text(done["text"], [page["page"] for page in pages if page["text"]], cancelled, emit))
    done["seconds"] = round(time.monotonic() - started, 1)
    log.info("read %d page(s), %d line(s), correction %s, in %.1f s", count, sum(page["lines"] for page in pages), done["correction"], done["seconds"])
    return done


def correct_text(text, page_numbers, cancelled, emit):
    """The corrector over the text of a read document (its pages with text, joined by a blank line; `page_numbers` are
    theirs): {"corrected", "changes", "correction"}. When the language model cannot run or fails, only {"correction":
    why}: the OCR text is still the answer."""
    suspects = len(corrector.words_to_check(text.split())[:corrector.RULES["most_words"]])
    if not suspects:                                           # every word is known: the language model is not needed
        return {"corrected": text, "changes": [], "correction": {"status": "done", "checked": 0}}

    def progress(word, words):
        if cancelled.is_set():
            raise ClientLeft
        emit({"event": "correcting", "word": word, "words": suspects})

    def check_cancel():
        if cancelled.is_set():
            raise ClientLeft

    check_cancel()
    release_reader()                                           # the reader's 4 GB go back before the language model takes 3 GB
    try:
        progress(0, 0)                                         # said before the language model starts: reading its 2.8 GB from the drive can take a minute
        corrector.verify_model()
        check_cancel()
        corrector.lm_start(check_cancel)
        check_cancel()
        corrected, changes = corrector.apply_checked(text, corrector.check_page(text, progress), corrector.CHOICE)
        page_of = lambda place: page_numbers[text.count("\n\n", 0, place)]   # page_text never holds an empty line, so a blank line is a page break
        return {"corrected": corrected, "correction": {"status": "done", "checked": suspects},
                "changes": [{"page": page_of(change["at"]), "from": change["from"], "to": change["to"]} for change in changes]}
    except RuntimeError as problem:                            # lm_start says why the language model cannot run now
        return {"correction": {"status": "skipped", "reason": str(problem)}}
    except ClientLeft:
        raise
    except Exception:
        log.exception("the correction failed")
        return {"correction": {"status": "failed"}}
    finally:
        corrector.lm_stop()
        if not CLOSING.is_set():
            try:
                reader().submit(len, "")                       # start the reader process again for the next upload; nobody waits for it here
            except Exception:                                  # it is started by the next upload instead
                release_reader()


def start_reading(count, page, correct):
    """Read a document on the worker thread; returns its events as they come. Closing the events (the client went
    away) stops the work after the page or the word in hand. The caller's slot is given back when the work ends."""
    loop, queue, cancelled = asyncio.get_running_loop(), asyncio.Queue(), threading.Event()

    def emit(event):
        loop.call_soon_threadsafe(queue.put_nowait, event)

    def work():
        try:
            emit(read_document(count, page, cancelled, correct, emit))
        except Refused as refused:
            emit(refused.event)
        except ClientLeft:
            pass
        except Exception:
            log.exception("reading a document failed")
            emit({"event": "error", "status": 500, "code": "failed", "message": "The OCR server could not read this file."})
        finally:
            SLOTS.release()
            emit(None)

    async def events():
        try:
            while (event := await queue.get()) is not None:
                yield event
        finally:
            cancelled.set()

    WORKER.submit(work)
    return events()


async def accept(request):
    """The events of reading a request's upload (see start_reading), or an HTTP error that says why it is not read."""
    megabytes = MAX_UPLOAD_BYTES // 1024 ** 2
    too_large = Refused(413, "too_large", f"The file is larger than {megabytes} MB.", megabytes)
    try:
        # a page of another website can post a form here without asking (CORS only hides the answer from it): refuse it
        if request.headers.get("origin", WEB_ORIGINS[0]) not in WEB_ORIGINS:
            raise Refused(403, "forbidden", "Only the local web app may send files here.")
        if not request.headers.get("content-length", "").isdigit():
            raise Refused(411, "unsupported", "The upload must state its size (Content-Length).")
        if int(request.headers["content-length"]) > MAX_UPLOAD_BYTES + 64 * 1024:     # the form adds a little around the file
            raise too_large
        if not SLOTS.acquire(blocking=False):                  # before the upload is read: a waiting upload costs memory too
            raise Refused(429, "busy", "The OCR server is reading other files; try again in a minute.")
        try:
            async with request.form(max_files=1, max_fields=1) as form:
                file = form.get("file")
                data = await file.read() if isinstance(file, UploadFile) else b""
            if not data:
                raise Refused(422, "unsupported", "Send one file in the form field 'file'.")
            if len(data) > MAX_UPLOAD_BYTES:
                raise too_large
            correct = request.query_params.get("correct", "1" if corrector and corrector.ON_BY_DEFAULT else "0") == "1"
            return start_reading(*await run_in_threadpool(open_document, data), correct)
        except BaseException:                                  # not started (also: the client left during the upload)
            SLOTS.release()
            raise
    except Refused as refused:
        raise HTTPException(refused.event["status"], refused.event) from None


@asynccontextmanager
async def lifespan(app):
    await asyncio.get_running_loop().run_in_executor(WORKER, lambda: reader().submit(len, "").result())   # the model is loaded when this answers
    log.info("model %s loaded; correction %s; listening for the web app at %s", page_reader.MODEL.parent.name,
             "unavailable" if not corrector else "on by default" if corrector.ON_BY_DEFAULT else "on request", ", ".join(WEB_ORIGINS))
    yield
    CLOSING.set()
    WORKER.submit(release_reader).result()                     # behind the document in hand, so that nothing is started after it


app = FastAPI(title="Mu'een OCR", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=WEB_ORIGINS, allow_methods=["GET", "POST"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])   # a web page elsewhere cannot reach it by another name


@app.get("/health")
def health():
    return {"status": "ok", "model": page_reader.MODEL.parent.name,
            "limits": {"upload_bytes": MAX_UPLOAD_BYTES, "pdf_pages": MAX_PAGES, "page_pixels": MAX_PAGE_PIXELS},
            "correction": {"available": bool(corrector), "by_default": bool(corrector and corrector.ON_BY_DEFAULT),
                           "language_model": corrector.LM_FILE.stem if corrector else None}}


@app.post("/ocr/stream")
async def ocr_stream(request: Request):
    events = await accept(request)
    return StreamingResponse((json.dumps(event, ensure_ascii=False) + "\n" async for event in events), media_type="application/x-ndjson")


@app.post("/ocr")
async def ocr(request: Request):
    async def last_event(events):
        async for last in events:
            pass
        return last

    async def client_left():
        while not await request.is_disconnected():
            await asyncio.sleep(0.5)

    async with aclosing(await accept(request)) as events:      # closing the events stops the reading
        reading, leaving = asyncio.ensure_future(last_event(events)), asyncio.ensure_future(client_left())
        await asyncio.wait({reading, leaving}, return_when=asyncio.FIRST_COMPLETED)
        leaving.cancel()
        if not reading.done():                                 # nobody waits for the answer
            reading.cancel()
            raise HTTPException(499)
    last = reading.result()
    if last["event"] == "error":
        raise HTTPException(last["status"], last)
    return {key: value for key, value in last.items() if key != "event"}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
