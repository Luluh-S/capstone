"""The model slots: search (engine), answer model (Qwen), OCR (Kraken, here or on the OCR Space; Claude as backup).

None has to be ready for the backend to start. A slot that is not ready makes its endpoint
answer 503 with the reason, and /health shows which slots are ready.

Tests (or another setup) can plug their own:
    models.set_engine(engine)   an engine.Engine, or anything with the same methods
    models.set_generate(fn)     fn(messages, max_tokens) -> text
    models.set_ocr(fn)          fn(file_bytes, file_name) -> text
"""
import time
import threading

from . import config, deepsa, ocr

_lock = threading.Lock()
_state = {"engine": None, "generate": None, "ocr": None, "engine_error": None}


class NotReady(Exception):
    pass


def set_engine(engine):
    _state["engine"] = engine


def set_generate(fn):
    _state["generate"] = fn


def set_ocr(fn):
    _state["ocr"] = fn


def get_engine():
    """Loads the laws once (about 20 s for both files), then reuses them."""
    if _state["engine"] is not None:
        return _state["engine"]
    if not (config.BOE_PATH or config.MOJ_PATH):
        raise NotReady("laws files not set: MUIN_BOE_PATH / MUIN_MOJ_PATH")
    with _lock:
        if _state["engine"] is None:
            from .engine import Engine
            try:
                _state["engine"] = Engine(config.BOE_PATH or None, config.MOJ_PATH or None)
            except (OSError, ValueError) as error:
                _state["engine_error"] = str(error)
                raise NotReady(f"laws files could not be read: {error}")
    return _state["engine"]


def get_generate():
    """generate(messages, max_tokens) -> text, for masked messages only."""
    if _state["generate"] is not None:
        return _state["generate"]
    if deepsa.ready():
        return lambda messages, max_tokens=1500: deepsa.chat(messages, max_tokens)
    raise NotReady("answer model not ready: set DEEPSA_API_KEY")


def _space():
    """The OCR Space client (made once). OCR_URL is the Space's id, like "user/muin-ocr", or its URL."""
    if _state.get("space") is None:
        from gradio_client import Client
        _state["space"] = Client(config.OCR_URL, token=config.OCR_TOKEN or None, verbose=False)
    return _state["space"]


def remote_ocr(data, name=""):
    """Scans and PDFs go to the OCR Space (ZeroGPU); Word and txt are read here."""
    if ocr.kind_of(data, name) not in ("image", "pdf"):
        return ocr.extract_text(data, name)
    import os
    import tempfile
    from gradio_client import handle_file
    suffix = os.path.splitext(name or "")[1] or (".pdf" if data[:4] == b"%PDF" else ".png")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "scan" + suffix)
        with open(path, "wb") as f:
            f.write(data)
        # the first call after a restart can fail while the connection is made: try once more with a new one
        for attempt in (1, 2):
            try:
                return _space().predict(handle_file(path), api_name="/read") or ""
            except Exception as e:  # asleep, out of GPU quota, bad token...
                _state["space"] = None
                if attempt == 2:
                    raise ocr.OcrNotReady(f"the OCR Space did not answer: {type(e).__name__}")
                time.sleep(2)


CLAUDE_PROMPT = ("Copy all the text in this file exactly as written, in its original language and line order. "
                 "Do not translate, explain or add anything. If there is no text, answer with nothing.")


def _claude():
    if _state.get("claude") is None:
        import anthropic
        _state["claude"] = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _state["claude"]


def _claude_file(data, kind):
    """The file as a Claude content block. Images become PNG (or JPEG if large), at most 2000 px on a side."""
    import base64
    import io
    if kind == "pdf":
        return {"type": "document",
                "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(data).decode()}}
    from PIL import Image
    image = Image.open(io.BytesIO(data)).convert("RGB")
    image.thumbnail((2000, 2000))
    out, media = io.BytesIO(), "image/png"
    image.save(out, "PNG")
    if out.tell() > 4_500_000:   # the API takes images up to 5 MB
        out, media = io.BytesIO(), "image/jpeg"
        image.save(out, "JPEG", quality=90)
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": base64.b64encode(out.getvalue()).decode()}}


def claude_ocr(data, name=""):
    """Reads a scan or PDF with Claude. Raises OcrNotReady when it can't."""
    import anthropic
    kind = ocr.kind_of(data, name)
    try:
        response = _claude().beta.messages.create(
            model=config.CLAUDE_OCR_MODEL,
            max_tokens=16000,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": [_claude_file(data, kind), {"type": "text", "text": CLAUDE_PROMPT}]}],
        )
    except anthropic.APIStatusError as e:
        raise ocr.OcrNotReady(f"Claude did not read the file: {e.status_code}")
    except anthropic.APIConnectionError:
        raise ocr.OcrNotReady("Claude could not be reached")
    if response.stop_reason == "refusal":
        raise ocr.OcrNotReady("Claude declined to read the file")
    return "".join(block.text for block in response.content if block.type == "text").strip()


def _weak(text):
    """True when Kraken found no text, or was unsure of most of the words (eg a dark screenshot)."""
    words = text.split()
    if len(words) < 3:
        return True
    unsure = text.count("[[")
    return unsure * 2 > len(words)


def with_backup(main):
    """Kraken first. Claude reads scans when Kraken fails or its text is weak."""
    def read(data, name=""):
        if ocr.kind_of(data, name) not in ("image", "pdf"):
            return main(data, name)
        try:
            text, error = main(data, name), None
        except ocr.OcrNotReady as e:
            text, error = "", e
        if not _weak(text):
            return text
        try:
            return claude_ocr(data, name) or text
        except ocr.OcrNotReady:
            if error and not text:
                raise error
            return text
    return read


def get_ocr():
    """fn(file_bytes, file_name) -> text. Text PDFs and Word files work even without Kraken."""
    if _state["ocr"]:
        return _state["ocr"]
    main = remote_ocr if config.OCR_URL else ocr.extract_text
    return with_backup(main) if config.ANTHROPIC_API_KEY else main


def status():
    engine = _state["engine"]
    return {
        "search": engine.stats() if engine is not None else ("not loaded yet" if (config.BOE_PATH or config.MOJ_PATH)
                                                               else "laws files not set"),
        "answer_model": _state["generate"] is not None or deepsa.ready(),
        "ocr_scans": _state["ocr"] is not None or bool(config.OCR_URL or config.ANTHROPIC_API_KEY) or ocr.kraken_ready(),
    }
