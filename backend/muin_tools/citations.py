import json
import re
from difflib import SequenceMatcher

from .text_utils import article_key, clean, lawyer_article_key, normalize

CLOSE_ENOUGH = 0.9  # similarity for "قريب" (a few OCR letters off)


def read_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                raise ValueError(f"{path} line {n}: not valid JSON")
    return rows


def is_canceled(status):
    """MoJ and BoE each have their own words for canceled articles and repealed laws."""
    word = normalize(str(status))
    return status == "canceled" or word.startswith("ملغ") or word.startswith("لاغ")


def row_status(article_status, law_status):
    """A law repealed as a whole cancels its articles, even when each article still says active."""
    if law_status and is_canceled(law_status):
        return "canceled"
    return article_status


def add(articles, law, number, version, current=False):
    key = (normalize(law), str(number))
    versions = articles.setdefault(key, [])
    if current:
        versions.insert(0, version)  # renumbered article: the "حالياً" number goes first
    else:
        versions.append(version)


def load_articles(boe_path, moj_path):
    """Both laws files -> {(law, number): [versions]}. A law can be in both files.
    boe_path can be None to use the MoJ file alone."""
    articles = {}

    skipped = []
    boe_rows = read_jsonl(boe_path) if boe_path else []
    for row in boe_rows:
        number = article_key(row["article"])
        if number is None:
            skipped.append(row["article"])
            continue
        source = "جريدة أم القرى" if "أم القرى" in row["source"] else "هيئة الخبراء"
        add(articles, row["law"], number, {
            "text": row["text"],
            "other_text": row["original_text"] + " " + " ".join(row["amendments"]),
            "status": row_status(row["article_state"], row.get("law_status")),
            "url": row["url"],
            "source": source,
        }, current="حاليا" in normalize(row["article"]))

    for row in read_jsonl(moj_path):
        add(articles, row["law_name"], lawyer_article_key(row["article_ref"]), {
            "text": row["text"],
            "other_text": str(row.get("amendment_notes", "")),
            "status": row_status(row["article_status"], row.get("law_status")),
            "url": row["source_url"],
            "source": "وزارة العدل",
        })

    # skipped rows are tables and clauses like "أولاً:". A skipped "المادة" row would be a real miss.
    print(f"loaded {len(articles)} articles, skipped {len(skipped)} rows that are not articles")
    for label in skipped:
        if "ماد" in label:
            print("check this label:", label)
    return articles


def compare_quote(quote, official):
    """'مطابق' if the quote is in the official text, 'قريب' if only a few letters differ.
    A quote that skips text with '...' must match in every part."""
    parts = [p for p in re.split(r"\.{3,}|…", quote) if clean(p)]
    if len(parts) > 1:
        results = [compare_quote(p, official) for p in parts]
        for level in ("غير مطابق", "قريب"):
            if level in results:
                return level
        return "مطابق"

    quote = clean(quote)
    official = clean(official)
    if not quote:
        return "غير مطابق"
    if quote in official:
        return "مطابق"

    # slide a window the size of the quote over the official text
    quote_len = len(quote.split())
    words = official.split()
    best = 0
    for i in range(max(1, len(words) - quote_len + 1)):
        window = " ".join(words[i:i + quote_len])
        best = max(best, SequenceMatcher(None, quote, window).ratio())

    if best >= CLOSE_ENOUGH:
        return "قريب"
    return "غير مطابق"


def check_citation(articles, law, number, quote=None):
    law = normalize(law)
    versions = articles.get((law, lawyer_article_key(number)), [])
    if not versions:
        # law_known False: the law name is wrong. True: the law is there but not this article.
        law_known = any(key[0] == law for key in articles)
        return {"found": False, "law_known": law_known, "match": None, "official_text": None,
                "sources": [], "status": None, "url": None, "count": 0}

    match = None
    if quote:
        results = [compare_quote(quote, v["text"] + " " + v["other_text"]) for v in versions]
        for level in ("مطابق", "قريب", "غير مطابق"):
            if level in results:
                match = level
                break

    sources = []
    for v in versions:
        if v["source"] not in sources:
            sources.append(v["source"])

    return {
        "found": True,
        "law_known": True,
        "match": match,
        "official_text": versions[0]["text"],
        "sources": sources,
        "status": versions[0]["status"],
        "url": versions[0]["url"],
        "count": len(versions),  # more than 1: same number in two files or two parts of one law
    }
