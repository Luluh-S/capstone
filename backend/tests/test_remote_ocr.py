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
