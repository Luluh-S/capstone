"""The model slots: search (engine), answer model (Qwen), OCR (Kraken).

None has to be ready for the backend to start. A slot that is not ready makes its endpoint
answer 503 with the reason, and /health shows which slots are ready.

Tests (or another setup) can plug their own:
    models.set_engine(engine)   an engine.Engine, or anything with the same methods
    models.set_generate(fn)     fn(messages, max_tokens) -> text
    models.set_ocr(fn)          fn(file_bytes, file_name) -> text
"""
import threading

from muin_tools.remote import make_remote_generate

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


def get_generate(parties=None):
    """generate(messages, max_tokens) -> text, for masked messages only."""
    if _state["generate"] is not None:
        return _state["generate"]
    if deepsa.ready():
        return lambda messages, max_tokens=1500: deepsa.chat(messages, max_tokens)
    if config.MODEL_URL and config.MODEL_KEY:
        # muin_tools' llama-server client; it also refuses to send a question that still has a name or number
        remote = make_remote_generate(config.MODEL_URL, config.MODEL_KEY, parties=parties)
        return lambda messages, max_tokens=1500: remote(messages)
    raise NotReady("answer model not ready: set DEEPSA_API_KEY (or MUIN_SERVER_URL / MUIN_API_KEY)")


def get_ocr():
    """fn(file_bytes, file_name) -> text. Text PDFs and Word files work even without Kraken."""
    return _state["ocr"] or ocr.extract_text


def status():
    engine = _state["engine"]
    return {
        "search": engine.stats() if engine is not None else ("not loaded yet" if (config.BOE_PATH or config.MOJ_PATH)
                                                               else "laws files not set"),
        "answer_model": _state["generate"] is not None or deepsa.ready() or bool(config.MODEL_URL and config.MODEL_KEY),
        "ocr_scans": _state["ocr"] is not None or ocr.kraken_ready(),
    }
