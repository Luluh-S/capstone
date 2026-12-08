"""Draft a memo part by part.

Form parts (parties, judgment data, signature) are filled here from the case data and never
go to the model. Model parts get the masked facts and, for legal parts, their own articles.
Then the whole memo is checked with memo_check and the names are put back.
"""
from .masking import mask, unmask
from .memo_check import check_memo
from .memo_types import get_memo_type
from .rag import article_info, format_articles, search, strip_thinking, verify

MEMO_PROMPT = """أنت "مُعين"، تكتب مذكرات قانونية للمحامين في السعودية.
القواعد:
1. اكتب القسم المطلوب فقط، بدون عنوانه وبدون مقدمة أو خاتمة.
2. لغة قانونية رسمية واضحة، بفقرات مترابطة.
3. استخدم الوقائع المعطاة فقط، ولا تضف وقائع أو أرقاماً أو تواريخ من عندك.
4. أي حكم قانوني تذكره اكتب مصدره بالشكل: [اسم النظام، المادة رقمها]، ومن المواد المعطاة فقط. إذا لم تجد مادة تدعمه فلا تذكر مادة.
5. إذا اقتبست نصاً من مادة فضعه بين « ».
6. الكلمات بين أقواس مربعة مثل [الطرف_أ] أسماء وأرقام مخفية، اتركها كما هي.
7. إذا جاء بعد نص المادة [تعديلات] فالنص بعد التعديل هو المعمول به."""

TODO = "يكمله المحامي"
NOT_NEEDED = "لا ينطبق"


# ---------- masking the case ----------

def people(case):
    """(name, role) for everyone named in the case, in the order they are listed."""
    found = [(p["name"], p["role"]) for p in case.get("parties", [])]
    for p in case.get("parties", []):
        if p.get("agent"):
            found.append((p["agent"], f"وكيل {p['role']}"))
    joinder = case.get("joinder") or {}
    if joinder.get("name"):
        found.append((joinder["name"], "المطلوب إدخاله"))
    if case.get("lawyer") and case["lawyer"] not in [name for name, _ in found]:
        found.append((case["lawyer"], "المحامي"))
    return found


def mask_case(case):
    """Masked facts, notes and requests, the mapping, and who is who (tokens only)."""
    names = [name for name, _ in people(case)]
    # ID and registration numbers are hidden as they are: the patterns in masking.py only know
    # some shapes, and a number of another shape must not reach the model either
    numbers = [case.get("case_number"), case.get("judgment", {}).get("number"), (case.get("joinder") or {}).get("id")]
    numbers += [p.get("id") for p in case.get("parties", [])]
    numbers = [str(n) for n in numbers if n]

    # mask the names one by one first, so the tokens follow the order of the parties
    mapping = {}
    for name in names:
        _, mapping = mask(name, parties=[name], mapping=mapping)
    token_of = {value: token for token, value in mapping.items()}
    roles = "، ".join(f"{token_of[name]} ({role})" for name, role in people(case))

    def hide(text):
        nonlocal mapping
        text, mapping = mask(text or "", parties=names, extra=numbers, mapping=mapping)
        return text

    masked = {
        "facts": hide(case.get("facts")),
        "points": hide(case.get("points")),
        "requests": [hide(r) for r in case.get("requests", [])],
        "judgment": "",
    }
    # the court and the date of the judgment are not personal, its number is never sent
    j = case.get("judgment", {})
    if j.get("court") or j.get("date"):
        masked["judgment"] = f"الحكم: صادر من {j.get('court') or 'المحكمة'} بتاريخ {j.get('date') or 'غير محدد'}"
    return masked, mapping, roles


# ---------- form parts, filled from the case data ----------

def fill_form(title, case, memo):
    if title == "رأس المذكرة":
        lines = [case.get("court") or "", case.get("circuit") or ""]
        if case.get("case_number"):
            lines.append(f"رقم القضية: {case['case_number']}")
        lines.append(memo["name"])
        return "\n".join(line for line in lines if line)

    if title == "بيانات الأطراف":
        lines = []
        for p in case.get("parties", []):
            line = f"{p['role']}: {p['name']}"
            if p.get("id"):
                line += f"، رقم الهوية أو السجل: {p['id']}"
            if p.get("address"):
                line += f"، العنوان: {p['address']}"
            if p.get("agent"):
                line += f"، ويمثله: {p['agent']}"
            lines.append(line)
        return "\n".join(lines) or TODO

    if title == "بيانات الحكم المعترض عليه":
        j = case.get("judgment", {})
        return "\n".join([
            f"رقم الحكم: {j.get('number') or TODO}",
            f"تاريخه: {j.get('date') or TODO}",
            f"المحكمة مصدرة الحكم: {j.get('court') or case.get('court') or TODO}",
        ])

    if title == "بيانات المطلوب إدخاله":
        other = case.get("joinder") or {}
        return f"{other.get('name') or TODO}، العنوان: {other.get('address') or TODO}"

    if title == "الختام":
        return "\n".join([
            "وتفضلوا بقبول فائق الاحترام والتقدير،",
            f"مقدمه: {case.get('lawyer') or TODO}",
            "التوقيع: ....................",
            f"تاريخ الإيداع: {case.get('filing_date') or TODO}",
        ])

    return TODO


# ---------- model parts ----------

def part_messages(part, memo, masked, roles, hits, written):
    previous = "\n\n".join(f"{title}:\n{text[:1200]}" for title, text in written) or "(لا شيء بعد)"
    question = "\n".join([
        f"اكتب قسم «{part['title']}» من {memo['name']}.",
        f"المطلوب في هذا القسم: {part['guide'] or part['title']}",
        f"الطول: حوالي {part['words']} كلمة.",
        f"هذا القسم اختياري: إذا لم ينطبق على الوقائع فاكتب فقط: {NOT_NEEDED}" if not part["required"] else "",
        "",
        f"الأطراف: {roles or 'غير محددين'}",
        masked["judgment"],
        f"الوقائع: {masked['facts'] or 'لم تذكر'}",
        f"ملاحظات المحامي: {masked['points'] or 'لا يوجد'}",
        "",
        f"ما كتب من المذكرة حتى الآن:\n{previous}",
    ])
    # the question part comes last, so remote.py checks the facts for names before sending
    user = f"المواد:\n{format_articles(hits)}\n\nالسؤال: {question}"
    return [{"role": "system", "content": MEMO_PROMPT}, {"role": "user", "content": user}]


def numbered(requests):
    return "\n".join(f"{n}. {r}" for n, r in enumerate(requests, start=1))


# ---------- the whole memo ----------

def draft_memo(memo_key, case, index, articles, generate, search_fn=None, k=8):
    """case: court, case_number, parties [{role, name, id, address, agent}], judgment
    {number, date, court}, facts, points, requests (optional), lawyer, filing_date,
    delivered_date (for the deadline), commercial, urgent.
    generate: a function that takes chat messages and returns the model's text."""
    memo = get_memo_type(memo_key)
    masked, mapping, roles = mask_case(case)

    sections = []
    written = []  # (title, masked text) of the model parts so far, for the next part
    for part in memo["parts"]:
        title = part["title"]

        if part["writer"] == "form":
            sections.append({"title": title, "writer": "form", "text": fill_form(title, case, memo)})
            continue

        if title == "الطلبات" and masked["requests"]:
            raw = numbered(masked["requests"])
            sections.append({"title": title, "writer": "lawyer", "text": unmask(raw, mapping)})
            written.append((title, raw))
            continue

        hits = []
        if part["law"]:
            query = f"{title} {masked['facts']} {masked['points']}"
            hits = search_fn(query, k) if search_fn else search(index, query, k=k)

        raw = strip_thinking(generate(part_messages(part, memo, masked, roles, hits, written)))
        if not part["required"] and raw.strip().rstrip(".") == NOT_NEEDED:
            continue
        check = verify(raw, hits, articles)
        check["problems"] = [p for p in check["problems"] if p != "الجواب بدون أي مادة"]
        written.append((title, raw))
        sections.append({
            "title": title,
            "writer": "model",
            "text": unmask(raw, mapping),
            "check": check,
            "sources": [f"{article_info(row)['law']}، المادة {article_info(row)['number']}" for _, row in hits],
        })

    text = "\n\n".join(s["text"] if s["title"] == "رأس المذكرة" else f"{s['title']}\n{s['text']}"
                       for s in sections)
    result = check_memo(text, memo_key, articles, start_date=case.get("delivered_date"),
                        commercial=case.get("commercial", False), urgent=case.get("urgent", False),
                        abroad=case.get("abroad", False), final=True)

    # what only the section check knows: an article the model was not given
    for s in sections:
        for problem in s.get("check", {}).get("problems", []):
            if "لم تعط للنموذج" in problem:
                result["problems"].append(f"{s['title']}: {problem}")
    result["ok"] = not result["problems"]

    todo = [s["title"] for s in sections if TODO in s["text"]]
    for title in todo:
        result["warnings"].append(f"فيه بيانات يكملها المحامي في: {title}")
    return {"memo_type": memo_key, "name": memo["name"], "sections": sections, "text": text,
            "check": result, "todo": todo}

