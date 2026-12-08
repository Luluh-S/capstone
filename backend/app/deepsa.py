"""deep.sa API: alEmbedding (search vectors) and chat (Qwen). Same calls as the RAG notebook."""
import random
import re
import threading
import time

import httpx
import numpy as np

from . import config

THINKING = re.compile(r"<think>.*?</think>", re.S)
_slots = threading.Semaphore(config.DEEPSA_MAX_PARALLEL)   # the plan allows 1 call at a time
_client = None


class DeepSAError(Exception):
    pass


def ready():
    return bool(config.DEEPSA_API_KEY)


def _http():
    global _client
    if _client is None:
        _client = httpx.Client(base_url=config.DEEPSA_URL, timeout=120,
                               headers={"Authorization": f"Bearer {config.DEEPSA_API_KEY}"})
    return _client


def call(path, body, tries=6):
    """POST with retries on network errors, 429 and 5xx (1, 2, 4 .. s + jitter)."""
    if not ready():
        raise DeepSAError("DEEPSA_API_KEY not set")
    problem = ""
    for attempt in range(tries):
        wait = min(30, 2 ** attempt) + random.random()
        try:
            with _slots:
                r = _http().post(path, json=body)
        except httpx.HTTPError as e:
            problem = repr(e)
            time.sleep(wait)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            problem = f"HTTP {r.status_code}"
            time.sleep(wait)
            continue
        if r.status_code >= 400:
            raise DeepSAError(f"deep.sa {path}: HTTP {r.status_code} {r.text[:200]}")
        return r.json()
    raise DeepSAError(f"deep.sa did not answer after {tries} tries: {path} ({problem})")


def embed(texts, input_type):
    """input_type: 'query' for questions, 'passage' for law chunks. Returns unit vectors."""
    data = call("/embeddings", {"model": config.EMBED_MODEL, "input": list(texts), "input_type": input_type})["data"]
    vectors = np.array([d["embedding"] for d in sorted(data, key=lambda d: d["index"])], dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def chat(messages, max_tokens=1500, model=None):
    body = {"model": model or config.CHAT_MODEL, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    reply = call("/chat/completions", body)["choices"][0]["message"].get("content") or ""
    reply = THINKING.sub("", reply).strip()
    if not reply:
        raise DeepSAError("the model returned an empty reply")
    return reply
