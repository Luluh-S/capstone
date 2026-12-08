"""The model slots: search (engine), answer model (Qwen), OCR (Kraken, here or on the OCR Space).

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


DARK = 110   # median grey level (0 black - 255 white) under which an image counts as light text on a dark page


def flip_if_dark(data, name=""):
    """The OCR model reads dark text on a light page. A dark image (a dark-mode screenshot: white text on a dark
    or coloured background) is turned to grey and its colours flipped first; every other file is left as it is."""
    if ocr.kind_of(data, name) != "image":
        return data
    import io
    from PIL import Image, ImageOps
    try:
        grey = ImageOps.grayscale(Image.open(io.BytesIO(data)))
        counts, seen = grey.histogram(), 0
        for level, n in enumerate(counts):
            seen += n
            if seen * 2 >= grey.width * grey.height:
                break
        if level >= DARK:
            return data
        out = io.BytesIO()
        ImageOps.invert(grey).save(out, "PNG")
        return out.getvalue()
    except Exception:  # not an image PIL can open: let the OCR say so
        return data


def local_ocr(data, name=""):
    return ocr.extract_text(flip_if_dark(data, name), name)


def remote_ocr(data, name=""):
    """Scans and PDFs go to the OCR Space (ZeroGPU); Word and txt are read here."""
    if ocr.kind_of(data, name) not in ("image", "pdf"):
        return ocr.extract_text(data, name)
    import os
    import tempfile
    from gradio_client import handle_file
    data = flip_if_dark(data, name)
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


def get_ocr():
    """fn(file_bytes, file_name) -> text. Text PDFs and Word files work even without Kraken."""
    if _state["ocr"]:
        return _state["ocr"]
    return remote_ocr if config.OCR_URL else local_ocr


def status():
    engine = _state["engine"]
    return {
        "search": engine.stats() if engine is not None else ("not loaded yet" if (config.BOE_PATH or config.MOJ_PATH)
                                                               else "laws files not set"),
        "answer_model": _state["generate"] is not None or deepsa.ready(),
        "ocr_scans": _state["ocr"] is not None or bool(config.OCR_URL) or ocr.kraken_ready(),
    }
