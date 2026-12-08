import pytest

from app import config, models, ocr

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


class FakeSpace:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def predict(self, file, api_name):
        if self.fail:
            raise ValueError("ZeroGPU quota exceeded")
        with open(file["path"], "rb") as f:
            self.calls.append((f.read(), api_name))
        return "نص الصورة"


@pytest.fixture
def space(monkeypatch):
    monkeypatch.setattr(config, "OCR_URL", "user/muin-ocr")
    fake = FakeSpace()
    monkeypatch.setattr(models, "_space", lambda: fake)
    return fake


def test_scans_go_to_the_space(space):
    assert models.get_ocr() is models.remote_ocr
    assert models.remote_ocr(PNG, "scan.png") == "نص الصورة"
    assert space.calls == [(PNG, "/read")]


def test_text_files_stay_on_the_backend(space):
    assert models.remote_ocr("نص عادي".encode(), "note.txt") == "نص عادي"
    assert space.calls == []


def test_space_down_means_ocr_not_ready(space):
    space.fail = True
    with pytest.raises(ocr.OcrNotReady):
        models.remote_ocr(PNG, "scan.png")
