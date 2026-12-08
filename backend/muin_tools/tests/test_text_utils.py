from muin_tools.text_utils import article_key, normalize

# Labels copied as they are written in laws_boe.jsonl


def test_article_written_in_words():
    assert article_key("المادة التاسعة والسبعون") == "79"
    assert article_key("المادة الثانية والعشرون:") == "22"
    assert article_key("المادة الحادية والثلاثون بعد المائة") == "131"
    assert article_key("(المادة الأولى)") == "1"


def test_article_written_in_digits():
    assert article_key("المادة (25)") == "25"
    assert article_key("المادة ١٢") == "12"


def test_repeated_articles_keep_mukarrar():
    assert article_key("( المادة العاشرة مكرر )") == "10 مكرر"
    assert article_key("المادة (14) مكرراً") == "14 مكرر"
    assert article_key("مادة (15 مكرر):") == "15 مكرر"
    assert article_key("( التاسعة عشرة مكرر )") == "19 مكرر"
    assert article_key("المادة ( 53 ) (مكرر2)") == "53 مكرر2"


def test_article_with_a_title_after_the_number():
    assert article_key("المادة العاشرة (بدل السكن)") == "10"
    assert article_key("المادة الثالثة عشرة (نظام العمل والتأمينات الاجتماعية) :") == "13"
    assert article_key("المادة الخامسة الإعداد لمشاركة الوفد") == "5"
    assert article_key("المادة (12) البت في الطلبات المتعارضة (المتعددة)") == "12"
    assert article_key("المادة رقم (25)") == "25"
    assert article_key("مادة (1) تعريفات") == "1"


def test_article_with_a_chapter_name_before_it():
    assert article_key("(الفصل الأول) ترتيب المحاكم المادة الثامنة:") == "8"
    assert article_key("ثانيًا- مجلس إدارة اتحاد الغرف ( المادة السابعة والأربعون )") == "47"


def test_labels_that_are_not_articles():
    assert article_key("الجدول رقم (2): الحد الأدنى لتصنيف اقتصاد الوقود للمركبات الحكومية") is None
    assert article_key("وثيقة ملحقة: قرار رقم: (177) وتاريخ: 19 / 7 / 1421 هـ.") is None
    assert article_key("0") is None
    assert article_key("جدول المخالفات رقم ( 1 )") is None
    assert article_key("أداة الإصدار: مرسوم ملكي رقم م/42 بتاريخ 2 / 7 / 1405") is None
    assert article_key("تعريفات") is None
    assert article_key("") is None


def test_normalize_keeps_letters_and_removes_marks():
    assert normalize("الأَحْكَامُ") == "الاحكام"
    assert normalize("يوماً") == "يوما"
    assert normalize("١٢") == "12"


def test_spelling_used_in_the_source():
    assert article_key("المادة الأربعة والأربعون:") == "44"
