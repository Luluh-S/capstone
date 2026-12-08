"""CER / WER for Arabic OCR with a fair normalization.

Why the normalization: the same text can be written with different letter forms
(أ/ا, ة/ه, ى/ي), diacritics, tatweel, Arabic-Indic or Western digits, and number runs
like 25/10/1439 may come out of the OCR in either order. None of that is a reading
error, so it should not count as one.

    from ocr_metrics import cer, wer
    cer(reference_text, ocr_text)
"""
import re

import jiwer

DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NUMBER_RUN = re.compile(r"\d+(?:\s*/\s*\d+)+")


def _sort_number_run(m: re.Match) -> str:
    parts = re.split(r"\s*/\s*", m.group())
    return "/".join(sorted(parts))


def normalize(text: str, keep_punct: bool = False) -> str:
    text = DIACRITICS.sub("", text).replace("ـ", "")
    text = re.sub("[إأآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = text.translate(DIGITS)
    text = NUMBER_RUN.sub(_sort_number_run, text)
    if not keep_punct:
        text = re.sub(r"[^\w\s/]", " ", text)
    return " ".join(text.split())


def cer(reference: str, hypothesis: str, keep_punct: bool = False) -> float:
    return jiwer.cer(normalize(reference, keep_punct), normalize(hypothesis, keep_punct) or "-")


def wer(reference: str, hypothesis: str, keep_punct: bool = False) -> float:
    return jiwer.wer(normalize(reference, keep_punct), normalize(hypothesis, keep_punct) or "-")


if __name__ == "__main__":
    assert normalize("بتاريخ ١٤٣٩/١٠/٢٥هـ") == normalize("بتاريخ 25/10/1439 هـ".replace(" هـ", "هـ"))
    assert cer("المحكمة التجارية", "المحكمه التجاريه") == 0
    print("ok")
