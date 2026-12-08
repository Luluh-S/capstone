import re

from hypothesis import given, settings
from hypothesis import strategies as st

from muin_tools.masking import mask, unmask

# Same checks as backend/tests/test_privacy.py, for the simpler version.

MEMO = (
    "تقدم المدعي خالد بن سعد العتيبي هوية رقم 1023456789 ضد شركة الأفق للتجارة، "
    "بموجب الصك رقم 4310102233 والسجل التجاري رقم 1010654321، "
    "وجواله 0551234567 وبريده k.otaibi@example.com والآيبان SA03 8000 0000 6080 1016 7519. "
    "وحضر عن المدعى عليه السيد فهد صالح القحطاني، وأكد المدعي خالد بن سعد العتيبي أقواله."
)


def test_masks_every_identifier_kind():
    text, mapping = mask(MEMO, parties=["خالد بن سعد العتيبي"])
    for raw in ["1023456789", "4310102233", "1010654321", "0551234567",
                "k.otaibi@example.com", "SA03 8000 0000 6080 1016 7519",
                "خالد بن سعد العتيبي", "فهد صالح القحطاني", "الأفق للتجارة"]:
        assert raw not in text, raw
    assert "[صك_1]" in text and "[سجل_1]" in text and "[هوية_1]" in text and "[منشأة_1]" in text
    assert "[الطرف_أ]" in text


def test_same_person_gets_same_token():
    text, mapping = mask(MEMO, parties=["خالد بن سعد العتيبي"])
    assert text.count("[الطرف_أ]") == 2


def test_amounts_and_dates_are_kept():
    text, mapping = mask("مبلغ 84,888 ريال بتاريخ 1445/03/12هـ")
    assert "84,888" in text and "1445/03/12" in text


def test_round_trip_restores_original():
    text, mapping = mask(MEMO, parties=["خالد بن سعد العتيبي"])
    assert unmask(text, mapping) == MEMO


def test_establishment_names_are_masked():
    text, mapping = mask("حرر كمبيالة لصالح مؤسسة الضوء للتوريد بمبلغ 120,000 ريال")
    assert "الضوء للتوريد" not in text and "[منشأة_1]" in text


def test_common_nouns_are_not_masked():
    original = "يمثل المدير الشركة أمام القضاء، وإلزام الشركة بتوزيع حصة المدعي، وتأسيس المؤسسة"
    text, mapping = mask(original)
    assert text == original and not mapping


def test_lawyer_extra_highlight():
    text, mapping = mask("شهد الشاهد ناصر الدوسري بذلك", extra=["ناصر الدوسري"])
    assert "ناصر الدوسري" not in text


def test_two_parties_get_different_letters():
    text, mapping = mask("بين أحمد علي وسعد خالد", parties=["أحمد علي", "سعد خالد"])
    assert "[الطرف_أ]" in text and "[الطرف_ب]" in text


ids = st.from_regex(r"[12][0-9]{9}", fullmatch=True)
phones = st.from_regex(r"05[0-9]{8}", fullmatch=True)
filler = st.sampled_from(["قدم", "المدعي", "طلبه", "بتاريخ اليوم", "، و", "مبلغ 500 ريال"])


@settings(max_examples=200)
@given(st.lists(st.one_of(ids, phones, filler), min_size=1, max_size=12))
def test_no_id_or_phone_survives_and_round_trip_holds(parts):
    original = " ".join(parts)
    text, mapping = mask(original)
    assert not re.search(r"(?<!\d)[12]\d{9}(?!\d)", text)
    assert not re.search(r"(?<!\d)05\d{8}(?!\d)", text)
    assert unmask(text, mapping) == original


def test_second_document_of_the_same_case_keeps_the_tokens():
    first, mapping = mask("صك الحكم ضد خالد العتيبي بموجب الصك رقم 4310102233", parties=["خالد العتيبي"])
    second, mapping = mask("مذكرة الخصم: خالد العتيبي، الصك رقم 4310102233، الصك رقم 4310109999",
                           parties=["خالد العتيبي"], mapping=mapping)
    assert "[الطرف_أ]" in second and "[صك_1]" in second and "[صك_2]" in second
    assert unmask(first, mapping) == "صك الحكم ضد خالد العتيبي بموجب الصك رقم 4310102233"


def test_party_name_with_extra_spaces():
    text, mapping = mask("ضد خالد العتيبي", parties=["  خالد العتيبي "])
    assert "خالد العتيبي" not in text


import os
import sys

import pytest

# compare with the old backend version when the backend folder is next to muin_tools
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
try:
    from muin.privacy import Masker
except ImportError:
    Masker = None

words = st.sampled_from(["قدم", "المدعي", "السيد فهد صالح القحطاني،", "شركة الأفق للتجارة بمبلغ",
                         "الصك رقم 4310102233", "السجل التجاري رقم 1010654321", "k.a@x.com",
                         "SA03 8000 0000 6080 1016 7519", "0551234567", "1023456789", "خالد العتيبي",
                         "مؤسسة الضوء للتوريد،", "الشركة", "، و", "1445/03/12هـ"])


@pytest.mark.skipif(Masker is None, reason="backend folder not found")
@settings(max_examples=300)
@given(st.lists(words, min_size=1, max_size=15))
def test_same_result_as_the_backend_masker(parts):
    original = " ".join(parts)
    old = Masker(parties=["خالد العتيبي"]).mask(original)
    text, mapping = mask(original, parties=["خالد العتيبي"])
    assert text == old.text
    assert mapping == old.mapping


# ---------- leaks found in review (OCR text is messy) ----------

def test_phones_written_with_spaces_or_country_code():
    for phone in ["055 512 3456", "+966 55 512 3456", "966555123456", "0555-123-456"]:
        text, mapping = mask(f"جواله {phone} للتواصل")
        assert phone not in text, phone
        assert unmask(text, mapping) == f"جواله {phone} للتواصل"


def test_arabic_digit_numbers_are_masked():
    original = "جواله ٠٥٥٥١٢٣٤٥٦ وهويته ١٠١٢٣٤٥٦٧٨"
    text, mapping = mask(original)
    assert "٠٥٥٥١٢٣٤٥٦" not in text and "١٠١٢٣٤٥٦٧٨" not in text
    assert unmask(text, mapping) == original


def test_lowercase_iban():
    text, mapping = mask("آيبان sa03 8000 0000 6080 1016 7519")
    assert "8000" not in text


def test_titled_names_without_a_comma_after_them():
    assert "العتيبي" not in mask("السيد خالد العتيبي ضد شركة النور")[0]
    assert "العتيبي" not in mask("السيد خالد العتيبي؛ حضر")[0]
    assert "الغامدي" not in mask("السيد أحمد بن محمد بن علي الغامدي، حضر")[0]


def test_party_name_split_by_a_new_line():
    text, mapping = mask("ضد سعد\nالقحطاني", parties=["سعد القحطاني"])
    assert "القحطاني" not in text


def test_long_titled_name():
    text, mapping = mask("حضر السيد محمد بن عبدالله بن فهد العتيبي بموجب الوكالة")
    assert "العتيبي" not in text and "بموجب الوكالة" in text


to_arabic = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


@settings(max_examples=200)
@given(st.lists(st.one_of(ids, phones, filler), min_size=1, max_size=12))
def test_arabic_digit_ids_and_phones_never_survive(parts):
    original = " ".join(parts).translate(to_arabic)
    text, mapping = mask(original)
    plain = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    assert not re.search(r"(?<!\d)[12]\d{9}(?!\d)", plain)
    assert not re.search(r"(?<!\d)05\d{8}(?!\d)", plain)
    assert unmask(text, mapping) == original
