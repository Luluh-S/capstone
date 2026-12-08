"""Tests of the word corrector: its rules without the language model, then the real language model (ASL-4B on the drive).

Run with the OCR tests:  .venv/bin/python -m pytest capstone_web/backend -q
"""
import hashlib, inspect, json, threading

import pytest

import corrector, ocr_api


def suspects(text):
    tokens = text.split()
    return [(tokens[number][start:end], candidates) for number, start, end, candidates in corrector.words_to_check(tokens)]


def test_the_corrector_is_the_one_the_notebook_measured():
    code = "".join(map(inspect.getsource, corrector.COPIED)) + corrector.RULEBOOK      # the functions and every fixed rule they use
    # Runtime-only cancellation hooks are outside the frozen scoring experiment.
    code = code.replace("def lm_start(check_cancel=lambda: None):", "def lm_start():")
    code = code.replace("    check_cancel()\n", "", 1).replace("    check_cancel()\n", "", 1).replace("        check_cancel()\n", "", 1)
    assert hashlib.sha256(code.encode()).hexdigest() == corrector.FROZEN["corrector_sha256"]
    with open(corrector.RUN / "vocabulary.json", "rb") as fh:
        assert hashlib.file_digest(fh, "sha256").hexdigest() == corrector.FROZEN["vocabulary_sha256"]
    assert corrector.VERDICT["choice"] == corrector.CHOICE and corrector.VERDICT["version"] == 4


def test_the_language_model_is_the_one_the_notebook_measured():
    checked = json.loads((corrector.RUN / "model_checked.json").read_text(encoding="utf-8"))   # the notebook's sha256 of the file
    assert corrector.LM_FILE.name == "ASL-4B-v1.Q4_K_M.gguf" and str(corrector.LM_FILE) == checked["path"]
    assert checked["sha256"] == corrector.FROZEN["language_model_sha256"] == corrector.VERDICT["language_model"]["sha256"]
    assert corrector.LM_FILE.stat().st_size == checked["bytes"]
    with corrector.LM_FILE.open("rb") as weights:
        assert hashlib.file_digest(weights, "sha256").hexdigest() == checked["sha256"]


def test_only_a_non_word_with_a_plainer_look_alike_is_a_suspect():
    assert suspects("وقد صضرف المبلغ للعامل") == [("صضرف", ["صرف"])]          # the user's example: the damma read as a second letter
    assert suspects("سنة ست («وسثين»، ثم")[0] == ("وسثين", ["وستين"])           # punctuation around the word is not part of it
    assert suspects("وقد صرف المبلغ للعامل بعد انتهاء العقد") == []             # known words are never looked at
    assert corrector.look_alikes("لورانت") == corrector.look_alikes("مصدرين") == []   # letters are only made plainer, never dropped freely


@pytest.mark.parametrize("text", [
    "المبلغ 4471عددأ و SARعددأ و Éعددأ و ٣عددأ",       # a token with a digit (either script) or a letter of another script
    "المادة السابغة والسبعون من نظام العمل",           # the words after المادة name the article
    "وبالمادة:السابغة منه",                           # ... also with particles in front and in the same token
    "للفقرة (السابغة) والبند\nالسابغة",               # ... in brackets, and across a line break
    "رقم الصضرف الخاص بها",
])
def test_protected_words_are_never_suspects(text):
    assert suspects("عددأ و السابغة و الصضرف") != []          # the same words are suspects when nothing protects them
    assert suspects(text) == []


def test_a_correction_never_becomes_a_negation():
    assert {"ليس", "ولست", "بعدم"} <= set(corrector.VOCABULARY)                # they would be candidates without the rule
    assert not any(corrector.look_alikes(word) for word in ("ليش", "ؤلست", "بعذم"))
    assert suspects("وهو ؤلست بعذم العلم") == []


def test_only_accepted_words_change_and_everything_else_stays_in_place():
    text = "وقد صضرف المبلع للعاملأ، 12.50 SAR\nسطر ثان"
    compared = [{"at": 4, "from": "صضرف", "compared": [("صرف", 9.0)]}, {"at": 9, "from": "المبلع", "compared": [("المبلغ", 6.0), ("المبلع", 5.5)]},
                {"at": 16, "from": "للعاملأ", "compared": [("للعامل", 1.0)]}]
    fixed, changes = corrector.apply_checked(text, compared, {"gain": 2, "lead": 2})
    assert fixed == "وقد صرف المبلع للعاملأ، 12.50 SAR\nسطر ثان"            # a close second candidate and a small gain: both left alone
    assert changes == [{"at": 4, "from": "صضرف", "to": "صرف"}]
    assert corrector.apply_checked(text, compared, {"gain": 20, "lead": 0}) == (text, [])


def test_the_language_model_repairs_the_reported_word_and_leaves_correct_text_alone():
    pages = ["وقد صضرف التعويض للمدعي بموجب الحكم النهائي\nحكمت المحكمة بإلزام المدعى عليها بأن تدفع للمدعي مبلغا قدره 12500 ريال",
             "وضمت اللجنة في مرحلتها عددأ من المؤمنين بوجوب التوحيد سنة ست وسثين"]
    text, events = "\n\n".join(pages), []
    answer = ocr_api.correct_text(text, [1, 3], threading.Event(), events.append)   # page 2 of the document was blank
    assert answer["correction"] == {"status": "done", "checked": 3}
    assert answer["changes"] == [{"page": 1, "from": "صضرف", "to": "صرف"}, {"page": 3, "from": "عددأ", "to": "عددا"}, {"page": 3, "from": "وسثين", "to": "وستين"}]
    assert answer["corrected"] == text.replace("صضرف", "صرف").replace("عددأ", "عددا").replace("وسثين", "وستين")
    assert events[0] == {"event": "correcting", "word": 0, "words": 3} and events[-1] == {"event": "correcting", "word": 3, "words": 3}
    assert corrector.LM_SERVER is None and not corrector.lm_ready()           # the language model is stopped again


def test_text_without_suspects_needs_no_language_model(monkeypatch):
    monkeypatch.setattr(corrector, "lm_start", lambda: pytest.fail("the language model was started for nothing"))
    text = "نظام العمل\nرقم القضية 4471"
    assert ocr_api.correct_text(text, [1], threading.Event(), None) == {"corrected": text, "changes": [], "correction": {"status": "done", "checked": 0}}


def test_when_the_language_model_cannot_run_the_ocr_text_is_still_the_answer(monkeypatch):
    def refuses(check_cancel=lambda: None):
        raise RuntimeError("the language model was not started: only 2.0 GB of memory is available")
    monkeypatch.setattr(corrector, "lm_start", refuses)
    answer = ocr_api.correct_text("وقد صضرف التعويض للمدعي", [1], threading.Event(), lambda event: None)
    assert answer == {"correction": {"status": "skipped", "reason": "the language model was not started: only 2.0 GB of memory is available"}}


def test_requested_but_unavailable_correction_is_reported(monkeypatch):
    monkeypatch.setattr(ocr_api, 'corrector', None)
    monkeypatch.setattr(ocr_api, 'read_in_reader', lambda source: ('ok', []))
    for requested, expected in [(True, 'skipped'), (False, 'off')]:
        answer = ocr_api.read_document(1, lambda n: b'', threading.Event(), requested, lambda event: None)
        assert answer['correction']['status'] == expected


def test_cancelled_correction_does_not_release_reader_or_start_model(monkeypatch):
    cancelled = threading.Event()
    cancelled.set()
    monkeypatch.setattr(ocr_api, 'release_reader', lambda: pytest.fail('reader released after cancellation'))
    with pytest.raises(ocr_api.ClientLeft):
        ocr_api.correct_text('وقد صضرف التعويض للمدعي', [1], cancelled, lambda event: None)


def test_cancellation_during_startup_stops_owned_model(monkeypatch, tmp_path):
    from types import SimpleNamespace
    cancelled, stopped = threading.Event(), []
    child = SimpleNamespace(poll=lambda: None, terminate=lambda: stopped.append(True), wait=lambda *args: None)
    def launch(*args, **kwargs):
        cancelled.set()
        return child
    monkeypatch.setattr(corrector, 'verify_model', lambda: None)
    monkeypatch.setattr(corrector, 'LM_SERVER', None)
    monkeypatch.setattr(corrector, 'LM_LOG', tmp_path / 'lm.log')
    monkeypatch.setattr(corrector, 'lm_ready', lambda: False)
    monkeypatch.setattr(corrector.psutil, 'virtual_memory', lambda: SimpleNamespace(available=10e9))
    monkeypatch.setattr(corrector.shutil, 'disk_usage', lambda path: SimpleNamespace(free=10e9))
    monkeypatch.setattr(corrector.subprocess, 'Popen', launch)
    monkeypatch.setattr(ocr_api, 'release_reader', lambda: None)
    monkeypatch.setattr(ocr_api, 'reader', lambda: SimpleNamespace(submit=lambda *args: None))
    monkeypatch.setattr(corrector, 'check_page', lambda *args: pytest.fail('scoring after cancellation'))
    with pytest.raises(ocr_api.ClientLeft):
        ocr_api.correct_text('وقد صضرف التعويض للمدعي', [1], cancelled, lambda event: None)
    assert stopped == [True] and corrector.LM_SERVER is None


def test_cancellation_in_preflight_never_launches_model(monkeypatch):
    from types import SimpleNamespace
    cancelled = threading.Event()
    def port_probe():
        cancelled.set()
        return False
    def check_cancel():
        if cancelled.is_set():
            raise ocr_api.ClientLeft
    monkeypatch.setattr(corrector, 'LM_SERVER', None)
    monkeypatch.setattr(corrector, 'lm_ready', port_probe)
    monkeypatch.setattr(corrector.psutil, 'virtual_memory', lambda: SimpleNamespace(available=10e9))
    monkeypatch.setattr(corrector.shutil, 'disk_usage', lambda path: SimpleNamespace(free=10e9))
    monkeypatch.setattr(corrector.subprocess, 'Popen', lambda *a, **kw: pytest.fail('launched after preflight cancellation'))
    with pytest.raises(ocr_api.ClientLeft):
        corrector.lm_start(check_cancel)


def test_wrong_model_returns_raw_text_with_skipped_notice(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(corrector, 'file_checksum', lambda path: ('0' * 64, 'computed'))
    monkeypatch.setattr(corrector, 'lm_start', lambda *a: pytest.fail('wrong weights launched'))
    monkeypatch.setattr(ocr_api, 'release_reader', lambda: None)
    monkeypatch.setattr(ocr_api, 'reader', lambda: SimpleNamespace(submit=lambda *args: None))
    answer = ocr_api.correct_text('وقد صضرف التعويض للمدعي', [1], threading.Event(), lambda event: None)
    assert answer['correction']['status'] == 'skipped'
    assert 'corrected' not in answer
