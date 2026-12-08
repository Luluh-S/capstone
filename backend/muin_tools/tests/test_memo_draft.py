import os
from datetime import date

from muin_tools.citations import load_articles
from muin_tools.memo_draft import draft_memo
from muin_tools.memo_types import MEMO_TYPES, model_parts
from muin_tools.rag import build_index, load_laws, search

HERE = os.path.dirname(os.path.abspath(__file__))
MOJ = os.path.join(HERE, "fixtures", "moj_sample.jsonl")
ARTICLES = load_articles(None, MOJ)
INDEX = build_index(load_laws(moj_path=MOJ))

CASE = {
    "court": "المحكمة التجارية بالرياض",
    "case_number": "4470001234",
    "parties": [
        {"role": "المعترض", "name": "خالد بن سعد العتيبي", "id": "1012345678", "agent": "المحامي فهد الحربي"},
        {"role": "المعترض ضده", "name": "شركة الضوء للتوريد", "id": "1010203040"},
    ],
    "judgment": {"number": "4470009999", "date": "1447/05/01", "court": "الدائرة التجارية الثالثة"},
    "facts": "تعاقد خالد بن سعد العتيبي مع شركة الضوء للتوريد، وجواله 0551234567، وصدر الحكم 4470009999 "
             "في القضية 4470001234 وتأخر تسليم الصورة.",
    "points": "الحكم أخطأ في حساب مهلة الاستئناف.",
    "lawyer": "المحامي فهد الحربي",
}

GROUNDS = ("أخطأ الحكم في حساب المهلة [نظام المحاكم التجارية، المادة 79]: "
           "«تكون المهلة المحددة للاستئناف على الأحكام (ثلاثين) يوماً». ويضر ذلك بـ [الطرف_أ].")


def fake_model(replies):
    """replies: {part title: text}. Returns the part's text, and keeps every message it gets."""
    calls = []

    def generate(messages):
        calls.append(messages)
        user = messages[-1]["content"]
        for title, text in replies.items():
            if f"«{title}»" in user:
                return text
        return "نص."
    return generate, calls


def good_model():
    return fake_model({"الوقائع": "تعاقد [الطرف_أ] مع [الطرف_ب].", "أسباب الاعتراض": GROUNDS,
                       "الطلبات": "1. قبول الاعتراض شكلاً.\n2. نقض الحكم."})


def all_text(calls):
    return "\n".join(m["content"] for messages in calls for m in messages)


def test_one_model_call_per_model_part():
    generate, calls = good_model()
    draft_memo("appeal", CASE, INDEX, ARTICLES, generate)
    assert len(calls) == len(model_parts(MEMO_TYPES["appeal"]))


def test_no_name_id_or_phone_reaches_the_model():
    generate, calls = good_model()
    draft_memo("appeal", CASE, INDEX, ARTICLES, generate)
    sent = all_text(calls)
    for secret in ["خالد", "العتيبي", "1012345678", "0551234567", "فهد الحربي", "الضوء للتوريد",
                   "4470001234", "4470009999"]:
        assert secret not in sent, secret


def test_names_come_back_in_the_memo_and_form_parts_are_filled():
    generate, _ = good_model()
    result = draft_memo("appeal", CASE, INDEX, ARTICLES, generate)
    text = result["text"]
    assert "خالد بن سعد العتيبي" in text and "1012345678" in text          # parties, filled locally
    assert "4470009999" in text and "1447/05/01" in text                  # judgment data
    assert "ويضر ذلك بـ خالد بن سعد العتيبي" in text                      # unmasked model text
    assert "[الطرف_" not in text


def test_good_draft_passes_the_memo_check():
    generate, _ = good_model()
    case = dict(CASE, delivered_date=date.today().isoformat())   # the deadline is checked too
    result = draft_memo("appeal", case, INDEX, ARTICLES, generate)
    assert result["check"]["ok"], result["check"]["problems"]
    assert result["check"]["missing_parts"] == []


def test_invented_article_in_a_section_is_reported():
    generate, _ = fake_model({"أسباب الاعتراض": "يخالف [نظام المحاكم التجارية، المادة 790]."})
    result = draft_memo("appeal", CASE, INDEX, ARTICLES, generate)
    assert not result["check"]["ok"]
    grounds = next(s for s in result["sections"] if s["title"] == "أسباب الاعتراض")
    assert "المادة غير موجودة في الملف" in grounds["check"]["problems"]


def test_requests_from_the_lawyer_are_used_as_they_are():
    generate, calls = good_model()
    case = dict(CASE, requests=["قبول الاعتراض شكلاً", "إلغاء الحكم"])
    result = draft_memo("appeal", case, INDEX, ARTICLES, generate)
    assert len(calls) == len(model_parts(MEMO_TYPES["appeal"])) - 1
    assert "1. قبول الاعتراض شكلاً" in result["text"] and "2. إلغاء الحكم" in result["text"]


def test_legal_parts_get_articles_and_facts_do_not():
    generate, calls = good_model()
    draft_memo("appeal", CASE, INDEX, ARTICLES, generate)
    by_part = {next(t for t in ("الوقائع", "أسباب الاعتراض", "الطلبات") if f"«{t}»" in c[-1]["content"]): c
               for c in calls}
    assert "[نظام المحاكم التجارية، المادة 79]" in by_part["أسباب الاعتراض"][-1]["content"]
    assert "(لا توجد مواد)" in by_part["الوقائع"][-1]["content"]


def test_the_facts_are_after_the_question_mark_so_the_leak_guard_sees_them():
    generate, calls = good_model()
    draft_memo("appeal", CASE, INDEX, ARTICLES, generate)
    user = calls[0][-1]["content"]
    assert user.index("السؤال:") < user.index("[الطرف_أ]")


def test_teammates_search_is_used():
    seen = []

    def teammate_search(query, k):
        seen.append(query)
        return search(INDEX, query, k=k)

    generate, _ = good_model()
    draft_memo("appeal", CASE, None, ARTICLES, generate, search_fn=teammate_search)
    assert seen and all("خالد" not in q for q in seen)


def test_every_memo_type_can_be_drafted():
    for key in MEMO_TYPES:
        generate, calls = good_model()
        result = draft_memo(key, CASE, INDEX, ARTICLES, generate)
        assert result["text"].startswith(CASE["court"]), key
        assert len(calls) >= 1, key


def test_optional_part_that_does_not_apply_is_left_out():
    generate, calls = fake_model({"طلب وقف التنفيذ": "لا ينطبق", "أسباب الاعتراض": GROUNDS})
    result = draft_memo("cassation", CASE, INDEX, ARTICLES, generate)
    assert "طلب وقف التنفيذ" not in [s["title"] for s in result["sections"]]
    stay = next(c for c in calls if "«طلب وقف التنفيذ»" in c[-1]["content"])
    assert "لا ينطبق" in stay[-1]["content"]          # the model is told it may say so


def test_party_ids_and_the_joined_person_never_reach_the_model():
    case = dict(CASE,
                parties=[dict(CASE["parties"][0], id="7001234567"), CASE["parties"][1]],
                joinder={"name": "سلمان بن عمر الحربي"},
                facts="سجل المؤسسة 7001234567، ونطلب إدخال سلمان بن عمر الحربي لأنه الكفيل.")
    generate, calls = good_model()
    result = draft_memo("joinder_request", case, INDEX, ARTICLES, generate)
    sent = all_text(calls)
    assert "7001234567" not in sent and "سلمان" not in sent
    assert "سلمان بن عمر الحربي" in result["text"]


def test_fields_left_for_the_lawyer_are_in_the_check():
    generate, _ = good_model()
    result = draft_memo("appeal", CASE, INDEX, ARTICLES, generate)   # no filing date in CASE
    assert any("الختام" in w for w in result["check"]["warnings"])
