"""Tests of the OCR service with the real model (they need the external drive).

Run:  .venv/bin/python -m pytest capstone_web/backend -q      (stop the OCR server first: the tests load the models themselves)
"""
import difflib, hashlib, inspect, io, json

import pytest
from PIL import Image, ImageDraw, ImageFont

import ocr_api, page_reader
from fastapi.testclient import TestClient

LINES = ["نظام العمل", "المادة السابعة والسبعون", "إذا أنهي العقد لسبب غير مشروع كان للطرف الذي أصابه ضرر",
         "من هذا الإنهاء الحق في تعويض تقدره هيئة تسوية الخلافات العمالية", "رقم القضية 4471"]


def page_picture(lines=LINES):
    """A clean printed page: the lines in Arial, right-aligned, black on white."""
    picture = Image.new("RGB", (1240, 1754), "white")
    pen, font = ImageDraw.Draw(picture), ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 40)
    for number, line in enumerate(lines):
        pen.text((1140, 160 + 110 * number), line, font=font, fill="black", anchor="ra", direction="rtl", language="ar")
    return picture


def as_file(picture, kind, **options):
    buffer = io.BytesIO()
    picture.save(buffer, kind, **options)
    return buffer.getvalue()


def send(client, data, path="/ocr", name="page.png", correct=0):
    """Upload a file. The word correction is off unless asked for: test_corrector.py tests it."""
    return client.post(path, params={"correct": correct}, files={"file": (name, data)})


@pytest.fixture(scope="module")
def client():
    with TestClient(ocr_api.app, base_url="http://127.0.0.1:8001") as started:    # loads the model once
        yield started


def test_the_reader_is_the_one_the_notebook_froze():
    copied = (page_reader.readable, page_reader.as_page, page_reader.load_page_reader, page_reader.page_text)
    frozen = json.loads(page_reader.FROZEN.read_text(encoding="utf-8"))["pipeline"]
    assert hashlib.sha256("".join(map(inspect.getsource, copied)).encode()).hexdigest() == frozen["reader_code_sha256"]
    assert frozen["recogniser"]["sha256"] == page_reader.MODEL_SHA256
    assert {"line_detector": {"text_direction": frozen["line_detector"]["text_direction"]}, "threads": frozen["threads"]} == page_reader.SETTINGS


def test_a_page_picture_is_read_in_reading_order(client):
    answer = send(client, as_file(page_picture(), "PNG"))
    assert answer.status_code == 200
    body = answer.json()
    assert body["pages"] == [{"page": 1, "text": body["text"], "lines": len(LINES), "unread_lines": 0}]
    assert body["correction"] == {"status": "off"} and "corrected" not in body
    read = body["text"].split("\n")
    assert (read[0], read[-1]) == (LINES[0], LINES[-1])            # top to bottom; Arabic right to left with the number in its place
    assert difflib.SequenceMatcher(None, body["text"], "\n".join(LINES)).ratio() > 0.95   # the model may miss a letter, not a line


def test_a_pdf_is_read_page_by_page_with_progress(client):
    first, second = page_picture(LINES[:2]), page_picture(LINES[-1:])
    answer = send(client, as_file(first, "PDF", resolution=150, save_all=True, append_images=[second]), "/ocr/stream", "scan.pdf")
    assert answer.status_code == 200
    events = [json.loads(line) for line in answer.text.splitlines()]
    assert events[:2] == [{"event": "page", "page": 1, "pages": 2}, {"event": "page", "page": 2, "pages": 2}]
    assert events[2]["event"] == "done" and [page["page"] for page in events[2]["pages"]] == [1, 2]
    assert events[2]["text"] == events[2]["pages"][0]["text"] + "\n\n" + events[2]["pages"][1]["text"]
    assert events[2]["pages"][0]["text"].startswith(LINES[0]) and "4471" in events[2]["pages"][1]["text"]


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "WEBP", "TIFF"])
def test_every_accepted_picture_format_opens(kind):
    count, page = ocr_api.open_document(as_file(page_picture(LINES[:1]), kind))
    assert count == 1 and page_reader.as_page(io.BytesIO(page(0))).size == (1240, 1754)


@pytest.mark.parametrize("data, status, code", [
    (b"this is a text file, not a scan", 415, "unsupported"),
    (b"", 422, "unsupported"),
    (as_file(Image.new("L", (7000, 7000), 255), "PNG"), 413, "too_large_picture"),
    (as_file(Image.new("L", (60, 80), 255), "PDF", save_all=True, append_images=[Image.new("L", (60, 80), 255)] * ocr_api.MAX_PAGES), 413, "too_many_pages"),
    (b"%PDF-1.7\nnot really a pdf", 422, "unreadable"),
    (as_file(page_picture(), "JPEG")[:3000], 422, "unreadable"),   # a picture cut off in the middle: found when the page is decoded
    (as_file(Image.new("L", (4000, 1000), 255), "PNG"), 422, "too_wide"),   # the detector's memory grows with the width
    (as_file(Image.new("L", (60, 80), 255), "TIFF", save_all=True, append_images=[Image.new("L", (60, 80), 255)]), 422, "unsupported"),
])
def test_what_cannot_be_read_is_refused_with_a_reason(client, data, status, code):
    for path in ("/ocr", "/ocr/stream"):
        answer = send(client, data, path)
        problem = answer.json()["detail"] if answer.status_code != 200 else json.loads(answer.text.splitlines()[-1])   # the stream reports a late problem as its last event
        assert (problem["status"], problem["code"]) == (status, code)
        assert "/" not in problem["message"]                       # no path of this computer in what the browser gets


def test_an_upload_over_the_size_limit_is_refused(client, monkeypatch):
    monkeypatch.setattr(ocr_api, "MAX_UPLOAD_BYTES", 1000)
    for size in (5_000, 200_000):                                  # caught after reading the form, and from the declared length alone
        answer = send(client, b"\0" * size)
        assert answer.status_code == 413 and answer.json()["detail"]["code"] == "too_large"


def test_a_refused_upload_does_not_keep_a_waiting_place(client):
    for _ in range(ocr_api.MAX_WAITING + 1):
        assert send(client, b"not a scan").status_code == 415      # 429 here would mean an earlier refusal kept its place


def test_only_the_local_web_app_may_call(client):
    upload = {"params": {"correct": 0}, "files": {"file": ("page.png", b"not a scan")}}
    assert client.post("/ocr", headers={"Origin": "https://example.org"}, **upload).json()["detail"]["code"] == "forbidden"
    assert client.post("/ocr", headers={"Origin": "http://localhost:3000"}, **upload).status_code == 415   # allowed in, then judged as a file
    assert client.get("/health", headers={"Origin": "http://localhost:3000"}).headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in client.get("/health", headers={"Origin": "https://example.org"}).headers
    assert client.get("/health", headers={"Host": "example.org"}).status_code == 400   # reached by another name: refused
