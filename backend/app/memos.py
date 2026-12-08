"""Memo drafting for the website, using the team's muin_tools memo code as it is.

muin_tools was written for its own laws index; here it gets our search (BM25 + alEmbedding)
and the same rows from our laws files, in the shape it reads.
"""
import base64
import io
import threading

import pandas as pd

from muin_tools.citations import add, read_jsonl, row_status
from muin_tools.memo_draft import draft_memo
from muin_tools.memo_export import build_docx
from muin_tools.memo_types import MEMO_TYPES
from muin_tools.remote import LeakError, find_leaks
from muin_tools.text_utils import article_key, lawyer_article_key, normalize

from . import config, models
from .memo_pdf import build_pdf

_lock = threading.Lock()
_data = {}


def load():
    """Raw rows by (source, id), and the {(law, number): [versions]} lookup the memo checker uses."""
    with _lock:
        if _data:
            return _data
        rows, articles = {}, {}
        for r in read_jsonl(config.BOE_PATH) if config.BOE_PATH else []:
            rows[("BOE", str(r["id"]))] = r
            number = article_key(r["article"])
            if number is not None:
                add(articles, r["law"], number, {
                    "text": r["text"], "other_text": r["original_text"] + " " + " ".join(r["amendments"]),
                    "status": row_status(r["article_state"], r.get("law_status")), "url": r["url"],
                    "source": "جريدة أم القرى" if "أم القرى" in r["source"] else "هيئة الخبراء",
                }, current="حاليا" in normalize(r["article"]))
        if config.MOJ_PATH:
            for r in pd.read_csv(config.MOJ_PATH).fillna("").to_dict("records"):
                rows[("MOJ", str(r["id"]))] = r
                add(articles, r["law_name"], lawyer_article_key(r["article_ref"]), {
                    "text": r["text"], "other_text": str(r["amendment_notes"]),
                    "status": row_status(r["article_status"], r["law_status"]), "url": r["source_url"],
                    "source": "وزارة العدل",
                })
        _data.update(rows=rows, articles=articles)
        return _data


def search_fn(engine, rows):
    """Our search, giving (score, raw row) pairs like muin_tools.rag.search does."""
    def search(query, k):
        hits = []
        for doc, d in engine.retrieve(query, k=k).items():
            a = engine.articles[doc]
            row = rows.get((a["source"], str(a["id"])))
            if row is not None:
                hits.append((d["score"], row))
        return hits
    return search


def types():
    return [{"key": key, "name": m["name"], "stage": m["stage"], "filed_by": m["filed_by"],
             "judgment": any(p["title"] == "بيانات الحكم المعترض عليه" for p in m["parts"]),
             "joinder": any(p["title"] == "بيانات المطلوب إدخاله" for p in m["parts"]),
             "deadline": bool(m.get("deadline"))}
            for key, m in MEMO_TYPES.items()]


def draft(memo_type, case):
    engine = models.get_engine()
    generate = models.get_generate()
    data = load()

    def safe_generate(messages):
        # the memo code masks the names and numbers first; this makes sure no ID, phone or IBAN slipped through
        # (names aren't checked word by word here: a word like "المؤسسة" in the facts is not a leak)
        if find_leaks(messages):
            raise LeakError("not sent: the facts still have an ID, phone or account number")
        return generate(messages)

    result = draft_memo(memo_type, case, None, data["articles"], safe_generate,
                        search_fn=search_fn(engine, data["rows"]))
    out = io.BytesIO()
    build_docx(result).save(out)
    result["docx"] = base64.b64encode(out.getvalue()).decode()
    result["pdf"] = base64.b64encode(build_pdf(result)).decode()
    return result
