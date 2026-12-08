import os

from muin_tools.citations import check_citation, compare_quote, load_articles

# Real rows copied from the two laws files (laws_boe.jsonl, moj_articles.jsonl).
HERE = os.path.dirname(os.path.abspath(__file__))
ARTICLES = load_articles(os.path.join(HERE, "fixtures", "boe_sample.jsonl"),
                         os.path.join(HERE, "fixtures", "moj_sample.jsonl"))

QUOTE_79 = "تكون المهلة المحددة للاستئناف على الأحكام (ثلاثين) يوماً من التاريخ المحدد لتسليم صورة نسخة الحكم"


def test_existing_article_with_exact_quote():
    result = check_citation(ARTICLES, "نظام المحاكم التجارية", 79, QUOTE_79)
    assert result["found"] is True
    assert result["match"] == "مطابق"


def test_article_label_with_colon_in_the_file_is_still_found():
    # in laws_boe.jsonl this one is written "المادة الثانية والعشرون:"
    result = check_citation(ARTICLES, "نظام المرافعات الشرعية", 22)
    assert result["found"] is True


def test_quote_with_different_hamza_and_diacritics_still_matches():
    quote = "تكون المهلة المحددة للاستئناف على الاحكام (ثلاثين) يوما من التاريخ المحدد لتسليم صورة نسخة الحكم"
    assert check_citation(ARTICLES, "نظام المحاكم التجارية", 79, quote)["match"] == "مطابق"


def test_quote_with_a_small_ocr_mistake_is_close():
    quote = "تكون المهلة المحددة للاستئناف على الأحكام (ثلاثين) يوماً من التاريخ المحدد لتسلبم صورة نسخة الحكم"
    assert check_citation(ARTICLES, "نظام المحاكم التجارية", 79, quote)["match"] == "قريب"


def test_wrong_number_of_days_does_not_match():
    quote = QUOTE_79.replace("ثلاثين", "ستين")
    assert check_citation(ARTICLES, "نظام المحاكم التجارية", 79, quote)["match"] != "مطابق"


def test_quote_from_another_article_does_not_match():
    quote = "إذا صادف آخر الموعد عطلة رسمية امتد إلى أول يوم عمل بعدها"
    assert check_citation(ARTICLES, "نظام المحاكم التجارية", 79, quote)["match"] == "غير مطابق"


def test_article_that_does_not_exist():
    result = check_citation(ARTICLES, "نظام المحاكم التجارية", 999, QUOTE_79)
    assert result["found"] is False
    assert result["match"] is None


def test_law_that_does_not_exist():
    assert check_citation(ARTICLES, "نظام غير موجود", 1)["found"] is False


def test_moj_regulation_numbers_like_1_2():
    result = check_citation(ARTICLES, "اللائحة التنفيذية لنظام التنفيذ", "1/2")
    assert result["found"] is True


def test_mukarrar_article_is_not_mixed_with_the_original():
    article_10 = check_citation(ARTICLES, "نظام وثائق السفر", 10)
    article_10_bis = check_citation(ARTICLES, "نظام وثائق السفر", "10 مكرر")
    assert article_10["found"] and article_10_bis["found"]
    assert article_10["official_text"] != article_10_bis["official_text"]
    # the lawyer can also write it in words
    same = check_citation(ARTICLES, "نظام وثائق السفر", "المادة العاشرة مكرر")
    assert same["official_text"] == article_10_bis["official_text"]


def test_quote_from_an_amendment_matches():
    # Basic Law Art. 5: paragraph (ب) was amended in 1438, the new wording is in the amendments
    quote = "ولا يكون من بعد أبناء الملك المؤسس ملكاً وولياً للعهد من فرع واحد من ذرية الملك المؤسس"
    assert check_citation(ARTICLES, "النظام الأساسي للحكم", 5, quote)["match"] == "مطابق"


def test_result_keeps_the_official_text_and_source():
    result = check_citation(ARTICLES, "نظام المحاكم التجارية", 79)
    assert "ثلاثين" in result["official_text"]
    assert set(result["sources"]) == {"هيئة الخبراء", "وزارة العدل"}


def test_renumbered_article_prefers_the_current_number():
    # Labor Law: "(المادة الحادية والثلاثون بعد المائتين حالياً) (المادة الأربعون بعد المائتين سابقاً)"
    result = check_citation(ARTICLES, "نظام العمل", 231)
    assert result["official_text"].startswith("إذا تكررت المخالفة")
    assert result["count"] == 2


def test_not_found_says_if_the_law_name_was_known():
    assert check_citation(ARTICLES, "نظام المحاكم التجارية", 999)["law_known"] is True
    assert check_citation(ARTICLES, "نظام غير موجود", 1)["law_known"] is False
    assert check_citation(ARTICLES, "نظام غير موجود", 1)["url"] is None


def test_corrupt_line_in_laws_file_names_the_line(tmp_path):
    import pytest
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"law": "x"}\n{broken\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        load_articles(str(bad), os.path.join(HERE, "fixtures", "moj_sample.jsonl"))


def test_moj_file_alone():
    only_moj = load_articles(None, os.path.join(HERE, "fixtures", "moj_sample.jsonl"))
    assert check_citation(only_moj, "نظام المحاكم التجارية", 79)["sources"] == ["وزارة العدل"]


def test_quote_with_dots_between_two_real_parts_matches():
    # lawyers skip the middle of an article with "..." (seen in a Kaggle memo)
    official = "١- يجب أن يتضمن صك الحكم الآتي:\nأ- البيانات الأساسية.\nب- منطوق الحكم، وأسبابه، والـرد على مـا تضمنه الطلب."
    assert compare_quote("يجب أن يتضمن صك الحكم... منطوق الحكم، وأسبابه، والرد على ما تضمنه الطلب", official) == "مطابق"
    assert compare_quote("يجب أن يتضمن صك الحكم … منطوق الحكم، وأسبابه", official) == "مطابق"


def test_quote_with_dots_and_a_made_up_part_does_not_match():
    official = "١- يجب أن يتضمن صك الحكم الآتي:\nب- منطوق الحكم، وأسبابه."
    assert compare_quote("يجب أن يتضمن صك الحكم... ويجوز للمحكمة رد الدعوى دون سماعها", official) == "غير مطابق"
