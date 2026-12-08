import json

import pytest

from muin_tools.access import CaseStore
from muin_tools.audit_log import log_event, read_events
from muin_tools.not_found import is_supported
from muin_tools.ocr_marks import mark_low_confidence


# ---------- not_found: same thresholds as backend/muin/config.py ----------

def test_dense_score_decides_when_available():
    assert is_supported(dense_score=0.60) is True
    assert is_supported(dense_score=0.58) is True
    assert is_supported(dense_score=0.50) is False
    assert is_supported(dense_score=0.50, bm25_score=20) is False


def test_bm25_is_used_without_dense():
    assert is_supported(bm25_score=9.0) is True
    assert is_supported(bm25_score=7.9) is False


def test_no_scores_means_the_search_failed():
    # a broken search is not the same as "the law has no source"
    with pytest.raises(ValueError):
        is_supported()


# ---------- ocr_marks: same 70% limit as backend/muin/config.py ----------

def test_low_confidence_words_get_brackets():
    words = [("صك", 95), ("رقم", 88), ("4310102233", 62), ("بتاريخ", 70)]
    assert mark_low_confidence(words) == "صك رقم [[4310102233]] بتاريخ"


def test_tesseract_minus_one_is_not_a_low_word():
    assert mark_low_confidence([("", -1), ("الحكم", 90)]) == "الحكم"


def test_custom_threshold():
    assert mark_low_confidence([("الحكم", 80)], threshold=85) == "[[الحكم]]"


# ---------- access ----------

def test_lawyer_sees_only_own_cases(tmp_path):
    store = CaseStore(str(tmp_path / "cases.json"))
    a = store.create_case("lawyer_1", "قضية أ")
    store.create_case("lawyer_2", "قضية ب")
    assert [c["title"] for c in store.list_cases("lawyer_1")] == ["قضية أ"]
    with pytest.raises(PermissionError):
        store.get_case(a, "lawyer_2")


def test_cases_are_saved_to_disk(tmp_path):
    path = str(tmp_path / "cases.json")
    store = CaseStore(path)
    case_id = store.create_case("lawyer_1", "قضية أ")
    store.add_document(case_id, "lawyer_1", {"name": "صك الحكم", "text": "..."})

    again = CaseStore(path)
    case = again.get_case(case_id, "lawyer_1")
    assert case["documents"][0]["name"] == "صك الحكم"


def test_other_lawyer_cannot_add_documents(tmp_path):
    store = CaseStore(str(tmp_path / "cases.json"))
    case_id = store.create_case("lawyer_1", "قضية أ")
    with pytest.raises(PermissionError):
        store.add_document(case_id, "lawyer_2", {"name": "x"})


def test_unknown_case(tmp_path):
    store = CaseStore(str(tmp_path / "cases.json"))
    with pytest.raises(KeyError):
        store.get_case("no-such-case", "lawyer_1")


# ---------- audit_log ----------

def test_events_are_added_in_order(tmp_path):
    path = str(tmp_path / "audit.jsonl")
    log_event(path, "draft_created", "lawyer_1", "case_1", "مسودة لائحة")
    log_event(path, "approved", "lawyer_1", "case_1")
    events = read_events(path)
    assert [e["action"] for e in events] == ["draft_created", "approved"]
    assert events[0]["details"] == "مسودة لائحة"
    assert "time" in events[0]


def test_log_is_never_overwritten(tmp_path):
    path = tmp_path / "audit.jsonl"
    log_event(str(path), "a", "lawyer_1", "case_1")
    log_event(str(path), "b", "lawyer_1", "case_1")
    lines = path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2
    assert json.loads(lines[0])["action"] == "a"


def test_filter_by_case(tmp_path):
    path = str(tmp_path / "audit.jsonl")
    log_event(path, "a", "lawyer_1", "case_1")
    log_event(path, "b", "lawyer_1", "case_2")
    assert [e["action"] for e in read_events(path, case_id="case_2")] == ["b"]


def test_reading_a_log_that_does_not_exist_yet(tmp_path):
    assert read_events(str(tmp_path / "none.jsonl")) == []


def test_corrupt_case_file_names_the_file(tmp_path):
    path = tmp_path / "cases.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="cases.json"):
        CaseStore(str(path))


def test_failed_save_does_not_keep_the_document(tmp_path):
    store = CaseStore(str(tmp_path / "cases.json"))
    case_id = store.create_case("lawyer_1", "قضية أ")
    store.path = str(tmp_path / "no_folder" / "cases.json")  # saving here fails
    with pytest.raises(OSError):
        store.add_document(case_id, "lawyer_1", {"name": "x"})
    assert store.get_case(case_id, "lawyer_1")["documents"] == []


def test_corrupt_line_in_audit_log_names_the_line(tmp_path):
    path = tmp_path / "audit.jsonl"
    log_event(str(path), "a", "lawyer_1", "case_1")
    with open(path, "a", encoding="utf-8") as f:
        f.write('{"action": "b", "lawy')  # crash in the middle of a write
    with pytest.raises(ValueError, match="line 2"):
        read_events(str(path))
