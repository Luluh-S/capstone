import json
import os

from muin_tools.citations import load_articles
from muin_tools.rag import (NOT_FOUND, answer_question, article_info, build_index, build_messages, is_canceled,
                            load_laws, parse_citations, parse_quotes, search, strip_thinking,
                            tokenize, verify)

HERE = os.path.dirname(os.path.abspath(__file__))
MOJ = os.path.join(HERE, "fixtures", "moj_sample.jsonl")  # real rows: Commercial Courts 79, Execution regulation 1/2
ARTICLES = load_articles(None, MOJ)
INDEX = build_index(load_laws(moj_path=MOJ))
HITS = search(INDEX, "كم مدة الاستئناف على حكم المحكمة التجارية؟")

GOOD = "المهلة ثلاثون يوماً [نظام المحاكم التجارية، المادة 79] وتبدأ من «التاريخ المحدد لتسليم صورة نسخة الحكم»."


def fake_model(reply):
    calls = []

    def generate(messages):
        calls.append(messages)
        return reply
    return generate, calls


# ---------- search ----------

def test_tokenize_drops_al_and_stop_words():
    assert tokenize("ما هي المهلة في المحاكم التجارية؟") == ["مهله", "محاكم", "تجاريه"]


def test_search_finds_the_right_article_first():
    assert HITS[0][1]["article_ref"] == "79"


def test_synonyms_help_the_search():
    # the question says "مدة" and the article says "المهلة"
    assert search(INDEX, "مدة", k=1)[0][1]["article_ref"] == "79"


def test_canceled_articles_are_not_loaded(tmp_path):
    f = tmp_path / "moj.jsonl"
    f.write_text(open(MOJ, encoding="utf-8").read().replace('"article_status": "active"', '"article_status": "canceled"', 1),
                 encoding="utf-8")
    assert len(load_laws(moj_path=str(f))) == len(load_laws(moj_path=MOJ)) - 1


# ---------- prompt ----------

def test_prompt_has_the_articles_with_their_labels():
    messages = build_messages("سؤال", HITS)
    assert messages[0]["role"] == "system" and NOT_FOUND in messages[0]["content"]
    assert "[نظام المحاكم التجارية، المادة 79]" in messages[1]["content"]
    assert "المادة الأصلية" not in messages[1]["content"]


# ---------- reading the answer ----------

def test_parse_citations_and_quotes():
    text = "حكم [نظام التحكيم، المادة 51] وحكم [اللائحة التنفيذية لنظام التنفيذ، المادة 1/2] ضد [الطرف_أ] «نص»"
    assert parse_citations(text) == [("نظام التحكيم", "51"), ("اللائحة التنفيذية لنظام التنفيذ", "1/2")]
    assert parse_quotes(text) == ["نص"]


def test_parse_citations_with_paragraph():
    # the model wrote this in a Kaggle memo, and the paragraph made the article look missing
    text = "[نظام المعاملات المدنية، المادة 173، الفقرة 2] و[نظام التحكيم، المادة 51, الفقرة (أ)]"
    assert parse_citations(text) == [("نظام المعاملات المدنية", "173"), ("نظام التحكيم", "51")]


def test_thinking_is_removed():
    assert strip_thinking("<think>planning...</think>\nالجواب") == "الجواب"


# ---------- verify ----------

def test_good_answer_passes():
    check = verify(GOOD, HITS, ARTICLES)
    assert check["ok"] and check["quotes"][0]["match"] == "مطابق"


def test_invented_article_is_caught():
    check = verify("المهلة ستون يوماً [نظام المحاكم التجارية، المادة 999]", HITS, ARTICLES)
    assert not check["ok"] and check["citations"][0]["found"] is False


def test_article_that_was_not_given_is_caught():
    check = verify("[اللائحة التنفيذية لنظام التنفيذ، المادة 1/2]", HITS[:1], ARTICLES)
    assert not check["ok"] and "لم تعط" in check["problems"][0]


def test_wrong_quote_is_caught():
    check = verify("[نظام المحاكم التجارية، المادة 79] «المهلة ستون يوماً من تاريخ النطق بالحكم»", HITS, ARTICLES)
    assert not check["ok"] and check["quotes"][0]["match"] == "غير مطابق"


def test_answer_without_any_article_is_caught():
    assert not verify("المهلة ثلاثون يوماً.", HITS, ARTICLES)["ok"]


def test_not_found_answer_is_fine():
    check = verify(NOT_FOUND, HITS, ARTICLES)
    assert check["ok"] and check["not_found"]


# ---------- the whole step ----------

def test_question_is_masked_before_the_model_and_answer_is_unmasked():
    generate, calls = fake_model("[الطرف_أ] " + GOOD)
    result = answer_question("موكلي خالد العتيبي هويته 1023456789، كم مدة الاستئناف على حكم المحكمة التجارية؟",
                             INDEX, ARTICLES, generate, parties=["خالد العتيبي"])
    sent = calls[0][1]["content"]
    assert "خالد العتيبي" not in sent and "1023456789" not in sent
    assert result["answer"].startswith("خالد العتيبي")
    assert result["check"]["ok"]
    assert "نظام المحاكم التجارية، المادة 79" in result["sources"]


# ---------- both files (MoJ and BoE) ----------


BOE = os.path.join(HERE, "fixtures", "boe_sample.jsonl")
BOTH_ROWS = load_laws(moj_path=MOJ, boe_path=BOE)
BOTH_INDEX = build_index(BOTH_ROWS)
BOTH_ARTICLES = load_articles(BOE, MOJ)


def boe_row(law, label):
    return next(r for r in BOTH_ROWS if r.get("law") == law and r.get("article") == label)


def test_article_info_reads_both_files():
    moj = next(r for r in BOTH_ROWS if r.get("law_name") == "نظام المحاكم التجارية")
    assert (article_info(moj)["law"], article_info(moj)["number"]) == ("نظام المحاكم التجارية", "79")
    assert article_info(boe_row("النظام الأساسي للحكم", "المادة الخامسة"))["number"] == "5"
    assert article_info(boe_row("نظام وثائق السفر", "( المادة العاشرة مكرر )"))["number"] == "10 مكرر"


def test_boe_amendments_go_with_the_text():
    # BoE keeps the old text in "text": the fine was raised from 5,000 to 100,000
    info = article_info(boe_row("نظام وثائق السفر", "المادة العاشرة"))
    assert "خمسة آلاف" in info["text"]
    assert "[تعديلات]" in info["text"] and "مائة ألف" in info["text"]


def test_search_finds_boe_article_and_prompt_shows_amendment():
    hits = search(BOTH_INDEX, "كم غرامة التغيير في معلومات جواز السفر؟")
    labels = [(article_info(r)["law"], article_info(r)["number"]) for _, r in hits]
    assert labels[0] == ("نظام وثائق السفر", "10")
    user = build_messages("كم الغرامة؟", hits)[1]["content"]
    assert "[نظام وثائق السفر، المادة 10]" in user and "مائة ألف" in user


def test_verify_boe_citation_with_amended_quote():
    hits = search(BOTH_INDEX, "كم غرامة التغيير في معلومات جواز السفر؟")
    answer = ("الغرامة لا تزيد على مائة ألف ريال [نظام وثائق السفر، المادة 10]: "
              "«يعاقب بغرامة لاتزيد على مائة ألف ريال أو بالمنع من السفر مدة لا تزيد على خمس سنوات أو بهما معاً»")
    check = verify(answer, hits, BOTH_ARTICLES)
    assert check["ok"], check["problems"]
    assert check["quotes"][0]["match"] == "مطابق"


def test_verify_mixed_moj_and_boe_citations():
    hits = search(BOTH_INDEX, "مدة الاستئناف في المحاكم التجارية") + \
           search(BOTH_INDEX, "الحكم في المملكة ملكي")
    answer = "المهلة ثلاثون يوماً [نظام المحاكم التجارية، المادة 79] ونظام الحكم ملكي [النظام الأساسي للحكم، المادة 5]."
    check = verify(answer, hits, BOTH_ARTICLES)
    assert check["ok"], check["problems"]


def test_canceled_boe_article(tmp_path):
    row = dict(boe_row("النظام الأساسي للحكم", "المادة الخامسة"), article="المادة السادسة", article_state="ملغاة")
    path = tmp_path / "boe.jsonl"
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

    assert is_canceled("ملغاة") and is_canceled("canceled") and not is_canceled("سارية")
    assert load_laws(boe_path=str(path)) == []               # left out of search
    articles = load_articles(str(path), MOJ)
    check = verify("[النظام الأساسي للحكم، المادة 6]", [(1.0, row)], articles)
    assert "المادة ملغاة" in check["problems"]               # and caught if the model cites it


def test_tables_and_clauses_are_not_loaded(tmp_path):
    row = dict(boe_row("النظام الأساسي للحكم", "المادة الخامسة"), article="جدول المخالفات رقم ( 1 )")
    path = tmp_path / "boe.jsonl"
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    assert load_laws(boe_path=str(path)) == []


def test_answer_question_with_a_teammates_search():
    seen = []

    def teammate_search(question, k):
        seen.append(question)
        return search(BOTH_INDEX, question, k=k)

    generate, calls = fake_model("الغرامة مائة ألف [نظام وثائق السفر، المادة 10].")
    result = answer_question("موكلي خالد العتيبي غيّر معلومات جواز السفر، كم الغرامة؟", None, BOTH_ARTICLES,
                             generate, parties=["خالد العتيبي"], search_fn=teammate_search)
    assert "خالد" not in seen[0]                       # the search gets the masked question too
    assert "نظام وثائق السفر، المادة 10" in result["sources"]
    assert result["check"]["ok"], result["check"]["problems"]


def test_long_amended_article_keeps_its_amendment_in_the_prompt():
    # 66 BoE articles have the amendment after 1,500 characters of old text
    row = dict(boe_row("نظام وثائق السفر", "المادة العاشرة"))
    row["text"] = "نص قديم " * 400 + row["text"]   # long old text before the amendment
    user = build_messages("كم الغرامة؟", [(1.0, row)])[1]["content"]
    assert "مائة ألف" in user


# ---------- repealed laws ----------

def write_rows(tmp_path, rows):
    path = tmp_path / "laws.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return str(path)


def test_boe_word_for_repealed_is_canceled():
    assert is_canceled("لاغي")


def test_active_article_in_a_repealed_moj_law(tmp_path):
    # the old appeal regulation is repealed as a whole, but each article still says "active"
    row = dict(next(r for r in INDEX["articles"] if r["article_ref"] == "79"),
               law_name="اللائحة التنفيذية لإجراءات الاستئناف", law_status="ملغي", article_status="active")
    path = write_rows(tmp_path, [row])
    assert load_laws(moj_path=path) == []
    check = verify("[اللائحة التنفيذية لإجراءات الاستئناف، المادة 79]", [(1.0, row)], load_articles(None, path))
    assert "المادة ملغاة" in check["problems"]


def test_active_article_in_a_repealed_boe_law(tmp_path):
    row = dict(boe_row("النظام الأساسي للحكم", "المادة الخامسة"), law_status="لاغي", article_state="سارية")
    path = write_rows(tmp_path, [row])
    assert load_laws(boe_path=path) == []
    check = verify("[النظام الأساسي للحكم، المادة 5]", [(1.0, row)], load_articles(path, MOJ))
    assert "المادة ملغاة" in check["problems"]


def test_load_laws_says_how_many_rows_were_not_articles(tmp_path, capsys):
    row = dict(boe_row("النظام الأساسي للحكم", "المادة الخامسة"), article="جدول المخالفات رقم ( 1 )")
    load_laws(boe_path=write_rows(tmp_path, [row]))
    assert "1" in capsys.readouterr().out
