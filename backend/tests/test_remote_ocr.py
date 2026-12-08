import pytest

from app import config, models, ocr

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


class FakeSpace:
    def __init__(self, fail=0):
        self.fail = fail          # how many calls fail before one works
        self.calls = []

    def predict(self, file, api_name):
        if self.fail:
            self.fail -= 1
            raise ValueError("ZeroGPU quota exceeded")
        with open(file["path"], "rb") as f:
            self.calls.append((f.read(), api_name))
        return "نص الصورة"


@pytest.fixture
def space(monkeypatch):
    monkeypatch.setattr(config, "OCR_URL", "user/muin-ocr")
    fake = FakeSpace()
    monkeypatch.setattr(models, "_space", lambda: fake)
    monkeypatch.setattr(models.time, "sleep", lambda s: None)
    return fake


def test_scans_go_to_the_space(space):
    assert models.get_ocr() is models.remote_ocr
    assert models.remote_ocr(PNG, "scan.png") == "نص الصورة"
    assert space.calls == [(PNG, "/read")]


def test_text_files_stay_on_the_backend(space):
    assert models.remote_ocr("نص عادي".encode(), "note.txt") == "نص عادي"
    assert space.calls == []


def test_a_first_failure_is_tried_again(space):
    space.fail = 1
    assert models.remote_ocr(PNG, "scan.png") == "نص الصورة"


def test_space_down_means_ocr_not_ready(space):
    space.fail = 2
    with pytest.raises(ocr.OcrNotReady):
        models.remote_ocr(PNG, "scan.png")


# --- Claude as the backup reader ---

class FakeClaude:
    def __init__(self, text="النص من Claude", stop="end_turn"):
        self.text, self.stop, self.calls = text, stop, []
        self.beta = self
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        block = type("Block", (), {"type": "text", "text": self.text})()
        return type("Response", (), {"content": [block], "stop_reason": self.stop})()


@pytest.fixture
def claude(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-key")
    fake = FakeClaude()
    monkeypatch.setattr(models, "_claude", lambda: fake)
    return fake


def _png():
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(out, "PNG")
    return out.getvalue()


def test_no_key_means_no_backup(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "OCR_URL", "")
    assert models.get_ocr() is ocr.extract_text


def test_good_kraken_text_is_kept(claude):
    read = models.with_backup(lambda d, n: "هذا نص واضح من الصورة")
    assert read(_png(), "scan.png") == "هذا نص واضح من الصورة"
    assert claude.calls == []


def test_claude_reads_when_kraken_fails(claude):
    def broken(d, n):
        raise ocr.OcrNotReady("the OCR Space did not answer")
    assert models.with_backup(broken)(_png(), "scan.png") == "النص من Claude"
    content = claude.calls[0]["messages"][0]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/png"


def test_claude_reads_when_kraken_is_unsure(claude):
    read = models.with_backup(lambda d, n: "[[ءبم]] [[ـــ]] [[لاس]] نص")
    assert read(_png(), "dark.png") == "النص من Claude"


def test_claude_reads_scanned_pdfs(claude):
    pdf = b"%PDF-1.4 fake"
    assert models.with_backup(lambda d, n: "")(pdf, "case.pdf") == "النص من Claude"
    assert claude.calls[0]["messages"][0]["content"][0]["type"] == "document"


def test_word_files_never_go_to_claude(claude):
    read = models.with_backup(ocr.extract_text)
    assert read("قصير".encode(), "note.txt") == "قصير"
    assert claude.calls == []


def test_refusal_keeps_kraken_text(claude):
    claude.stop = "refusal"
    assert models.with_backup(lambda d, n: "[[x]] [[y]] [[z]]")(_png(), "scan.png") == "[[x]] [[y]] [[z]]"


def test_both_fail_raises(claude):
    claude.stop = "refusal"
    def broken(d, n):
        raise ocr.OcrNotReady("down")
    with pytest.raises(ocr.OcrNotReady):
        models.with_backup(broken)(_png(), "scan.png")
