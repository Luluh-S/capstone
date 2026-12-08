"""Pinned model files: resumable parallel range download, SHA-256 verification and a checksum cache."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

REPO = "SalahALHaismawi/Nuqta-Arabic-OCR-4B-GGUF"
REVISION = "f4fdd78f8bfce76caac5f9e9b6f12d5b0bede140"
LICENSE = "Apache-2.0"
CHECKSUM_CACHE = ".sha256-cache.json"


@dataclass(frozen=True)
class ModelFile:
    name: str
    size: int
    sha256: str

    @property
    def url(self) -> str:
        return f"https://huggingface.co/{REPO}/resolve/{REVISION}/{self.name}"


MODEL = ModelFile("nuqta-ocr-4b-Q4_K_M.gguf", 2_899_676_000,
                  "f404e54dbedd6984058b512c5401fa3288b3debf14f4213cd1bc2ce31e961e5e")
MMPROJ = ModelFile("nuqta-ocr-4b-mmproj-f16.gguf", 672_423_072,
                   "69499fb23498321a16c6467084e55cf9a294d69b49809c8b962df5db4ab11026")


def sha256_file(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _load_cache(cache_path: Path) -> dict:
    try:
        cache = json.loads(cache_path.read_text())
    except (OSError, ValueError):
        return {}
    return cache if isinstance(cache, dict) else {}


def remember_checksum(path: Path, digest: str) -> None:
    cache_path = path.parent / CHECKSUM_CACHE
    cache = _load_cache(cache_path)
    st = path.stat()
    cache[path.name] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": digest}
    try:
        cache_path.write_text(json.dumps(cache, indent=2) + "\n")
    except OSError:
        pass  # a read-only model directory only costs re-hashing next time


def file_checksum(path: Path) -> tuple[str, str]:
    """(sha256, source) where source is "cache" when size and mtime match the cached entry, else "computed".
    The cache lives next to the file so a 3 GB model is not re-hashed on every run."""
    entry = _load_cache(path.parent / CHECKSUM_CACHE).get(path.name)
    st = path.stat()
    wanted = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    if isinstance(entry, dict) and entry == {**wanted, "sha256": entry.get("sha256")} \
            and re.fullmatch(r"[0-9a-f]{64}", str(entry["sha256"])):
        return entry["sha256"], "cache"
    digest = sha256_file(path)
    remember_checksum(path, digest)
    return digest, "computed"


def _read_state(state_path: Path, size: int, chunk: int) -> set[int]:
    """Chunk offsets already downloaded; an unreadable or implausible checkpoint restarts from zero."""
    try:
        done = json.loads(state_path.read_text())
    except (OSError, ValueError):
        return set()
    if isinstance(done, list) and all(type(s) is int and 0 <= s < size and s % chunk == 0 for s in done):
        return set(done)
    return set()


def _write_state(state_path: Path, done: set[int]) -> None:
    tmp = state_path.with_name(state_path.name + ".tmp")
    tmp.write_text(json.dumps(sorted(done)))
    tmp.replace(state_path)  # atomic: an interrupted write never leaves a broken checkpoint


def download(url: str, dest: Path, size: int, sha256: str, connections: int = 8,
             chunk: int = 8 * 1024 * 1024, log=print) -> None:
    """Download with parallel HTTP range requests, resumable via a .part file plus a done-chunk list.
    Skips the download when dest already exists with the expected checksum."""
    if connections < 1:
        raise ValueError("connections must be at least 1")
    if dest.exists():
        digest, _ = file_checksum(dest)
        if digest == sha256:
            log(f"already present and verified: {dest}")
            return
        raise RuntimeError(f"{dest} exists but its sha256 is {digest}, expected {sha256}; move it away and retry")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part, state_path = dest.with_name(dest.name + ".part"), dest.with_name(dest.name + ".part.json")
    done = _read_state(state_path, size, chunk) if part.exists() else set()
    fd = os.open(part, os.O_RDWR | os.O_CREAT)
    lock = threading.Lock()
    got = [sum(min(chunk, size - s) for s in done)]
    t0 = time.monotonic()

    def fetch(start: int) -> None:
        end = min(start + chunk, size) - 1
        for attempt in range(8):
            try:
                req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "python-urllib/3"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    if r.status != 206:
                        raise RuntimeError(f"expected HTTP 206, got {r.status}")
                    off = start
                    while off <= end and (buf := r.read(min(1 << 18, end + 1 - off))):  # never past this chunk
                        os.pwrite(fd, buf, off)
                        off += len(buf)
                if off != end + 1:
                    raise RuntimeError(f"short read: {off - start} of {end + 1 - start} bytes")
                with lock:
                    done.add(start)
                    got[0] += end + 1 - start
                    _write_state(state_path, done)
                    log(f"{got[0] / size:6.1%}  {got[0] >> 20} MiB  {time.monotonic() - t0:5.0f}s")
                return
            except Exception as e:  # any transport failure is retried
                log(f"chunk at {start}: attempt {attempt + 1} failed: {e}")
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"chunk at {start} failed permanently")

    try:
        os.ftruncate(fd, size)
        with ThreadPoolExecutor(connections) as ex:
            list(ex.map(fetch, [s for s in range(0, size, chunk) if s not in done]))
    finally:
        os.close(fd)
    digest = sha256_file(part)
    if digest != sha256:
        part.unlink()
        state_path.unlink(missing_ok=True)
        raise RuntimeError(f"sha256 mismatch for {dest.name}: got {digest}, expected {sha256}; partial file removed")
    part.replace(dest)
    state_path.unlink(missing_ok=True)
    remember_checksum(dest, digest)
    log(f"OK {dest} {digest}")
