import os

import pytest

from muin_tools.citations import check_citation, is_canceled, load_articles
from muin_tools.deadlines import RULES
from muin_tools.memo_types import MEMO_TYPES, get_memo_type, model_parts

# the full law file is too big for the repo; point to it to run the article test
MOJ_FULL = os.environ.get("MUIN_MOJ")


def test_every_memo_has_what_the_drafter_needs():
    for key, memo in MEMO_TYPES.items():
        for field in ("name", "stage", "filed_by", "for_court", "parts", "articles", "deadline", "attachments"):
            assert field in memo, (key, field)
        titles = [p["title"] for p in memo["parts"]]
        assert len(titles) == len(set(titles)), key
        assert titles[0] == "رأس المذكرة" and titles[-1] == "الختام", key
        assert model_parts(memo), key
        for p in model_parts(memo):
            assert p["words"] > 0, (key, p["title"])


def test_court_memos_have_requests_and_opinion_does_not_go_to_court():
    for key, memo in MEMO_TYPES.items():
        if memo["for_court"]:
            assert any(p["title"] == "الطلبات" for p in memo["parts"]), key
    assert MEMO_TYPES["legal_opinion"]["for_court"] is False
    assert MEMO_TYPES["legal_notice"]["for_court"] is False


def test_deadline_rules_exist():
    for key, memo in MEMO_TYPES.items():
        if isinstance(memo["deadline"], dict):
            for court in memo["deadline"].values():
                assert (court, "normal") in RULES, (key, court)


def test_appeal_parts_follow_article_188():
    # art 188: the judgment, its number and date, the grounds, the requests, signature and date
    titles = [p["title"] for p in MEMO_TYPES["appeal"]["parts"]]
    for needed in ("بيانات الحكم المعترض عليه", "أسباب الاعتراض", "الطلبات", "الختام"):
        assert needed in titles


def test_unknown_memo_type():
    with pytest.raises(ValueError):
        get_memo_type("not_a_memo")


@pytest.mark.skipif(not MOJ_FULL, reason="set MUIN_MOJ to the full moj_articles.jsonl")
def test_every_article_exists_and_is_not_canceled():
    articles = load_articles(None, MOJ_FULL)
    for key, memo in MEMO_TYPES.items():
        for law, number in memo["articles"]:
            result = check_citation(articles, law, number)
            assert result["found"], (key, law, number)
            assert not is_canceled(result["status"]), (key, law, number)
