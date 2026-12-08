import os

import pytest
from docx import Document
from docx.oxml.ns import qn

from muin_tools.memo_draft import draft_memo
from muin_tools.memo_export import clean_line, export_memo, find_soffice
from muin_tools.tests.test_memo_draft import ARTICLES, CASE, INDEX, good_model


def make_draft():
    generate, _ = good_model()
    return draft_memo("appeal", CASE, INDEX, ARTICLES, generate)


def test_word_file_is_right_to_left_with_the_real_names(tmp_path):
    path = str(tmp_path / "memo.docx")
    export_memo(make_draft(), path, pdf=False)
    doc = Document(path)
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "خالد بن سعد العتيبي" in text and "أسباب الاعتراض" in text
    assert "[الطرف_" not in text
    for p in doc.paragraphs:
        assert p._p.pPr.find(qn("w:bidi")) is not None
        for run in p.runs:
            assert run._r.rPr.find(qn("w:rtl")) is not None


def test_citations_are_written_the_lawyers_way():
    line = clean_line("كما في [نظام المحاكم التجارية، المادة 79] وغيرها")
    assert line == "كما في (المادة 79 من نظام المحاكم التجارية) وغيرها"
    assert clean_line("- نقطة") == "• نقطة"
    assert clean_line("## عنوان") == "عنوان"


def test_missing_data_is_highlighted_for_the_lawyer(tmp_path):
    path = str(tmp_path / "memo.docx")
    export_memo(make_draft(), path, pdf=False)   # no filing date in CASE
    doc = Document(path)
    marked = [r for p in doc.paragraphs for r in p.runs if r.font.highlight_color is not None]
    assert marked and all("يكمله المحامي" in r.text for r in marked)


@pytest.mark.skipif(not find_soffice(), reason="LibreOffice is not installed")
def test_pdf_is_made(tmp_path):
    paths = export_memo(make_draft(), str(tmp_path / "memo.docx"))
    assert os.path.getsize(paths["pdf"]) > 1000


def fake_soffice(tmp_path, exit_code):
    script = tmp_path / "soffice"
    script.write_text(f"#!/bin/sh\necho 'fake failure' >&2\nexit {exit_code}\n")
    script.chmod(0o755)
    return str(script)


def test_an_old_pdf_is_never_returned(tmp_path, monkeypatch):
    import muin_tools.memo_export as export
    path = str(tmp_path / "memo.docx")
    (tmp_path / "memo.pdf").write_bytes(b"old pdf from last time")
    monkeypatch.setattr(export, "find_soffice", lambda: fake_soffice(tmp_path, 0))   # runs, makes nothing
    with pytest.raises(RuntimeError):
        export_memo(make_draft(), path)


def test_pdf_error_says_the_word_file_is_saved(tmp_path, monkeypatch):
    import muin_tools.memo_export as export
    path = str(tmp_path / "memo.docx")
    monkeypatch.setattr(export, "find_soffice", lambda: fake_soffice(tmp_path, 1))
    with pytest.raises(RuntimeError) as error:
        export_memo(make_draft(), path)
    assert path in str(error.value) and "fake failure" in str(error.value)
    assert os.path.exists(path)
