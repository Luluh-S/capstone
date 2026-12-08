import json
import os
from datetime import date

from muin_tools.citations import load_articles
from muin_tools.memo_check import check_memo, find_sections, parse_written_citations

HERE = os.path.dirname(os.path.abspath(__file__))
MOJ = os.path.join(HERE, "fixtures", "moj_sample.jsonl")  # Commercial Courts 79, regulation 1/2
ARTICLES = load_articles(None, MOJ)

GOOD_APPEAL = """فضيلة رئيس وأعضاء محكمة الاستئناف بالرياض
مذكرة اعتراض بطلب الاستئناف

بيانات الأطراف
المعترض: [الطرف_أ]
المعترض ضده: [الطرف_ب]

بيانات الحكم المعترض عليه
الحكم رقم 123 وتاريخ 1447/05/01هـ

الوقائع
أقام المعترض ضده دعواه بمطالبة مالية، وصدر الحكم بإلزام المعترض.

أسباب الاعتراض
أولاً: خالف الحكم المهلة النظامية، إذ تنص المادة (79) من نظام المحاكم التجارية على أن المهلة ثلاثون يوماً
[نظام المحاكم التجارية، المادة 79]: «تكون المهلة المحددة للاستئناف على الأحكام (ثلاثين) يوماً».

الطلبات
1. قبول الاعتراض شكلاً.
2. نقض الحكم والحكم برد الدعوى.

الختام
والله الموفق، مقدمه المحامي، التوقيع، تاريخ الإيداع."""


def test_sections_are_found_with_numbering_and_colons():
    text = "أولاً: الوقائع:\nنص\n2- أسباب الاعتراض\nنص\nالطلبات :\nنص"
    found = [title for title, _ in find_sections(text, "appeal")]
    assert found == ["الوقائع", "أسباب الاعتراض", "الطلبات"]


def test_heading_also_names_are_accepted():
    found = [title for title, _ in find_sections("أوجه الاعتراض\nنص\nطلبات المعترض\nنص", "appeal")]
    assert found == ["أسباب الاعتراض", "الطلبات"]


def test_good_appeal_passes():
    # the deadline has to be checked too, so the memo needs the date the judgment was delivered
    result = check_memo(GOOD_APPEAL, "appeal", ARTICLES, start_date="2026-01-01", filing_date=date(2026, 1, 10))
    assert result["ok"], result["problems"]
    assert result["missing_parts"] == []


def test_appeal_without_grounds_is_rejected():
    text = GOOD_APPEAL.replace("أسباب الاعتراض", "ملاحظات")
    result = check_memo(text, "appeal", ARTICLES)
    assert "أسباب الاعتراض" in result["missing_parts"]
    assert not result["ok"]
    assert any("م10" in p for p in result["problems"])       # the article that says why


def test_written_citations_are_read():
    found = parse_written_citations("تنص المادة (79) من نظام المحاكم التجارية على", ARTICLES)
    assert found == [("نظام المحاكم التجارية", "79")]
    found = parse_written_citations("وفق المادة التاسعة والسبعين من نظام المحاكم التجارية", ARTICLES)
    assert found == [("نظام المحاكم التجارية", "79")]


def test_invented_article_in_written_form_is_caught():
    text = GOOD_APPEAL.replace("المادة (79) من نظام", "المادة (790) من نظام")
    result = check_memo(text, "appeal", ARTICLES)
    assert any("790" in p for p in result["problems"])


def test_canceled_article_is_caught(tmp_path):
    rows = [json.loads(line) for line in open(MOJ, encoding="utf-8") if line.strip()]
    rows[0]["law_status"] = "ملغي"
    path = tmp_path / "moj.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    result = check_memo(GOOD_APPEAL, "appeal", load_articles(None, str(path)))
    assert any("ملغاة" in p for p in result["problems"])


def test_cassation_that_only_refers_to_the_appeal_memo_has_no_grounds():
    text = (GOOD_APPEAL.replace("مذكرة اعتراض بطلب الاستئناف", "مذكرة اعتراض بطلب النقض")
            .replace("أولاً: خالف الحكم المهلة النظامية، إذ تنص المادة (79) من نظام المحاكم التجارية على أن المهلة ثلاثون يوماً\n"
                     "[نظام المحاكم التجارية، المادة 79]: «تكون المهلة المحددة للاستئناف على الأحكام (ثلاثين) يوماً».",
                     "نحيل إلى ما ورد في مذكرة الاعتراض المقدمة لمحكمة الاستئناف."))
    result = check_memo(text, "cassation", ARTICLES)
    assert any("م42" in p for p in result["problems"])


def test_masked_names_left_in_the_final_memo():
    result = check_memo(GOOD_APPEAL, "appeal", ARTICLES, final=True)
    assert any("مخفية" in p for p in result["problems"])


def test_late_appeal_is_a_problem():
    late = check_memo(GOOD_APPEAL, "appeal", ARTICLES, start_date="2026-01-01", filing_date=date(2026, 6, 1))
    assert any("انتهت المدة" in p for p in late["problems"])
    on_time = check_memo(GOOD_APPEAL, "appeal", ARTICLES, start_date="2026-01-01", filing_date=date(2026, 1, 10))
    assert on_time["deadline"]["last_day"] == date(2026, 2, 1)   # Jan 31 is a Saturday
    assert on_time["ok"], on_time["problems"]


def test_appeal_reminds_about_new_requests():
    result = check_memo(GOOD_APPEAL, "appeal", ARTICLES)
    assert any("م186" in w for w in result["warnings"])


def test_pages_are_estimated():
    result = check_memo(GOOD_APPEAL + "\n" + "كلمة " * 900, "appeal", ARTICLES)
    assert result["pages"] >= 3


# ---------- found by the code review ----------

def test_empty_required_part_counts_as_missing():
    text = GOOD_APPEAL.replace(
        "أولاً: خالف الحكم المهلة النظامية، إذ تنص المادة (79) من نظام المحاكم التجارية على أن المهلة ثلاثون يوماً\n"
        "[نظام المحاكم التجارية، المادة 79]: «تكون المهلة المحددة للاستئناف على الأحكام (ثلاثين) يوماً».", "")
    result = check_memo(text, "appeal", ARTICLES, start_date="2026-01-01", filing_date=date(2026, 1, 10))
    assert "أسباب الاعتراض" in result["missing_parts"]
    assert not result["ok"]


def test_a_role_word_inside_a_sentence_is_not_a_parties_part():
    text = "موضوع الدعوى\nمطالبة\nالوقائع\nقال المدعي إنه سلم البضاعة\nالأسانيد\nنص\nالطلبات\nنص"
    assert "بيانات الأطراف" in check_memo(text, "statement_of_claim", ARTICLES)["missing_parts"]


def test_unknown_law_in_prose_is_a_problem_and_plural_articles_are_warned():
    text = GOOD_APPEAL + "\nوفق المادة 75 من نظام المرافعات المدنية، والمادتين 5 و6 من نظام المحاكم التجارية."
    result = check_memo(text, "appeal", ARTICLES)
    assert any("المرافعات المدنية" in p for p in result["problems"])
    assert any("المادتين" in w for w in result["warnings"])


def test_deadline_that_could_not_be_checked_is_a_problem():
    result = check_memo(GOOD_APPEAL, "appeal", ARTICLES)
    assert any("ما انحسبت المدة" in p for p in result["problems"])


def test_masked_tokens_are_warned_even_when_not_final():
    result = check_memo(GOOD_APPEAL, "appeal", ARTICLES, start_date="2026-01-01", filing_date=date(2026, 1, 10))
    assert any("مخفية" in w for w in result["warnings"])


def test_urgent_without_an_urgent_rule_is_warned_and_abroad_adds_60_days():
    result = check_memo(GOOD_APPEAL, "criminal_appeal", ARTICLES, start_date="2026-01-01",
                        filing_date=date(2026, 1, 10), urgent=True)
    assert any("مستعجل" in w for w in result["warnings"])
    far = check_memo(GOOD_APPEAL, "appeal", ARTICLES, start_date="2026-01-01",
                     filing_date=date(2026, 3, 1), abroad=True)
    assert far["deadline"]["days"] == 90 and far["ok"], far["problems"]


def test_long_cassation_grounds_that_refer_back_are_warned():
    long_ref = "نحيل إلى ما ورد في مذكرة الاعتراض المقدمة لمحكمة الاستئناف. " + "وكذلك " * 200
    text = GOOD_APPEAL.replace("أولاً: خالف الحكم", long_ref + "\nأولاً: خالف الحكم")
    result = check_memo(text, "cassation", ARTICLES)
    assert any("م42" in w for w in result["warnings"] + result["problems"])
