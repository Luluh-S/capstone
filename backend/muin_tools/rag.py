import math
import re

from .citations import check_citation, is_canceled, read_jsonl, row_status
from .masking import mask, unmask
from .text_utils import article_key, clean, lawyer_article_key, normalize

NOT_FOUND = "ما لقيت مصدر في المواد المتاحة"

SYSTEM_PROMPT = """أنت "مُعين"، مساعد قانوني للمحامين في السعودية.
القواعد:
1. جاوب من المواد المعطاة فقط، ولا تستخدم معلوماتك الخاصة.
2. بعد كل حكم قانوني اكتب مصدره بالشكل: [اسم النظام، المادة رقمها] بنفس الكتابة الموجودة في المواد.
3. إذا اقتبست نصاً من مادة فضعه بين « ».
4. إذا كانت المواد لا تجيب عن السؤال فاكتب فقط: ما لقيت مصدر في المواد المتاحة
5. الجواب قصير وواضح بالعربية، بدون مقدمات.
6. الكلمات بين أقواس مربعة مثل [الطرف_أ] أسماء مخفية، اتركها كما هي.
7. إذا جاء بعد نص المادة [تعديلات] فالنص بعد التعديل هو المعمول به."""

STOP_WORDS = {
    "في", "من", "علي", "الي", "عن", "ما", "ماذا", "هل", "او", "و", "ان", "اذا", "كم", "متي",
    "التي", "الذي", "مع", "هذا", "هذه", "ذلك", "كل", "لا", "وش", "ايش", "كيف", "هو", "هي",
    "قد", "به", "بها", "له", "لها", "عند", "بعد", "قبل", "اي", "يكون", "تكون", "اقدر", "بعض",
}
# the same legal idea written with different words (after tokenize)
SYNONYMS = {
    "مده": ["مهله", "ميعاد"], "مهله": ["مده", "ميعاد"], "ميعاد": ["مده", "مهله"],
    "حكم": ["احكام"], "احكام": ["حكم"], "محكمه": ["محاكم"], "محاكم": ["محكمه"],
    "دعوي": ["دعاوي"], "دعاوي": ["دعوي"], "عقد": ["عقود"], "عقود": ["عقد"],
    "حق": ["حقوق"], "حقوق": ["حق"], "شاهد": ["شهود", "شهاده"], "شهود": ["شهاده"],
    "زوج": ["زوجين", "زوجه"], "زوجه": ["زوجين", "زوج"], "زوجين": ["زوج", "زوجه"],
}
PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال")


# ---------- reading the laws files ----------
# MoJ rows: law_name, article_ref ("79"), article_status ("canceled"), text is already amended.
# BoE rows: law, article ("المادة الخامسة"), article_state ("ملغاة"), text is the original text
# and the amendments are in their own list, so they have to go with it.
# Both files also have law_status: a law repealed as a whole cancels all its articles.

def article_text(row):
    # some MoJ texts end with the site's "المادة الأصلية" link label
    text = re.sub(r"\s*المادة الأصلية\s*$", "", row["text"]).strip()
    notes = [n.strip() for n in row.get("amendments") or [] if n.strip() and n.strip()[:40] not in text]
    if notes:
        text += "\n[تعديلات]\n" + "\n".join(notes)
    return text


def article_info(row):
    """One article from either file -> law, number, text, status.
    number is None for tables and clauses like "أولاً:", which are not articles."""
    if "law_name" in row:
        return {"law": row["law_name"], "number": lawyer_article_key(row["article_ref"]),
                "text": article_text(row), "status": row_status(row["article_status"], row.get("law_status"))}
    return {"law": row["law"], "number": article_key(row["article"]),
            "text": article_text(row), "status": row_status(row["article_state"], row.get("law_status"))}


def load_laws(moj_path=None, boe_path=None, active_only=True):
    """Rows from one or both files, ready for search. Canceled articles and rows that are
    not articles are left out."""
    rows = []
    skipped = 0
    for path in (moj_path, boe_path):
        if not path:
            continue
        for row in read_jsonl(path):
            info = article_info(row)
            if info["number"] is None:
                skipped += 1
                continue
            if active_only and is_canceled(info["status"]):
                continue
            rows.append(row)
    print(f"search index: {len(rows)} articles, skipped {skipped} rows that are not articles")
    return rows


# ---------- BM25 search ----------

def tokenize(text):
    words = []
    for word in clean(text).split():
        for p in PREFIXES:
            if word.startswith(p) and len(word) - len(p) >= 3:
                word = word[len(p):]
                break
        if word.startswith("و") and len(word) > 4:
            word = word[1:]
        if len(word) > 1 and word not in STOP_WORDS:
            words.append(word)
    return words


def build_index(articles):
    docs = []
    for row in articles:
        info = article_info(row)
        docs.append(tokenize(info["law"] + " " + info["text"]))

    df = {}
    for doc in docs:
        for word in set(doc):
            df[word] = df.get(word, 0) + 1

    n = len(docs)
    idf = {word: math.log(1 + (n - count + 0.5) / (count + 0.5)) for word, count in df.items()}
    avg_len = sum(len(d) for d in docs) / max(1, n)
    return {"articles": articles, "docs": docs, "idf": idf, "avg_len": avg_len}


def search(index, question, k=8, k1=1.5, b=0.75):
    words = set(tokenize(question))
    for word in list(words):
        words.update(SYNONYMS.get(word, []))
    scores = []
    for i, doc in enumerate(index["docs"]):
        score = 0.0
        for word in words:
            tf = doc.count(word)
            if tf == 0:
                continue
            norm = tf + k1 * (1 - b + b * len(doc) / index["avg_len"])
            score += index["idf"][word] * tf * (k1 + 1) / norm
        if score > 0:
            scores.append((score, i))

    scores.sort(reverse=True)
    return [(score, index["articles"][i]) for score, i in scores[:k]]


# ---------- prompt ----------

def shorten(text, max_chars):
    """Cut a long article, but never cut away its amendments: in BoE rows the old text
    comes first and the amended text after the amendments mark."""
    body, mark, notes = text.partition("[تعديلات]")
    if not mark:
        return text[:max_chars]
    return body[:max_chars].rstrip() + "\n[تعديلات]" + notes[:max_chars]


def format_articles(hits, max_chars=1500):
    parts = []
    for score, row in hits:
        info = article_info(row)
        parts.append(f"[{info['law']}، المادة {info['number']}]\n{shorten(info['text'], max_chars)}")
    return "\n\n".join(parts) if parts else "(لا توجد مواد)"


def build_messages(question, hits, max_chars=1500):
    user = f"المواد:\n{format_articles(hits, max_chars)}\n\nالسؤال: {question}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


# ---------- checking the answer ----------

def strip_thinking(text):
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def parse_citations(answer):
    """'[نظام التحكيم، المادة 51]' -> [('نظام التحكيم', '51')]
    A paragraph after the number ('المادة 173، الفقرة 2') is dropped, we check the article."""
    found = []
    for law, number in re.findall(r"\[([^\[\]]+?)\s*[،,]\s*المادة\s*([^\[\]]+?)\]", answer):
        number = re.split(r"[،,]", number)[0]
        found.append((law.strip(), number.strip()))
    return found


def parse_quotes(answer):
    return [q.strip() for q in re.findall(r"«([^»]+)»", answer) if q.strip()]


def verify(answer, hits, articles):
    """articles: from citations.load_articles. hits: what the model was given,
    or None for a text the lawyer wrote himself (then that check is skipped)."""
    given = set()
    for _, row in hits or []:
        info = article_info(row)
        given.add((normalize(info["law"]), info["number"]))
    not_found = NOT_FOUND in answer

    citations = []
    for law, number in parse_citations(answer):
        result = check_citation(articles, law, number)
        key = (normalize(law), lawyer_article_key(number))
        if not result["found"]:
            problem = "المادة غير موجودة في الملف"
        elif hits is not None and key not in given:
            problem = "المادة موجودة لكن لم تعط للنموذج"
        elif is_canceled(result["status"]):
            problem = "المادة ملغاة"
        else:
            problem = None
        citations.append({"law": law, "article": number, "found": result["found"], "problem": problem})

    quotes = []
    for quote in parse_quotes(answer):
        best = "غير مطابق"
        for c in citations:
            if c["found"]:
                match = check_citation(articles, c["law"], c["article"], quote)["match"]
                if match == "مطابق" or (match == "قريب" and best != "مطابق"):
                    best = match
        quotes.append({"quote": quote, "match": best})

    problems = [c["problem"] for c in citations if c["problem"]]
    problems += ["اقتباس غير مطابق: " + q["quote"][:40] for q in quotes if q["match"] == "غير مطابق"]
    if not not_found and not citations:
        problems.append("الجواب بدون أي مادة")

    return {"not_found": not_found, "citations": citations, "quotes": quotes,
            "problems": problems, "ok": not problems}


# ---------- the whole step ----------

def answer_question(question, index, articles, generate, parties=None, k=8, search_fn=None):
    """generate: a function that takes chat messages and returns the model's text.
    search_fn: another search to use instead of ours (a teammate's), called as
    search_fn(masked_question, k) and returning [(score, row), ...] with rows from the
    MoJ or BoE file. index can be None when search_fn is given."""
    masked_question, mapping = mask(question, parties=parties)
    if search_fn:
        hits = search_fn(masked_question, k)
    else:
        hits = search(index, masked_question, k=k)
    messages = build_messages(masked_question, hits)

    raw = strip_thinking(generate(messages))
    check = verify(raw, hits, articles)

    sources = []
    for _, row in hits:
        info = article_info(row)
        sources.append(f"{info['law']}، المادة {info['number']}")

    return {
        "question": question,
        "answer": unmask(raw, mapping),
        "sources": sources,
        "check": check,
    }
