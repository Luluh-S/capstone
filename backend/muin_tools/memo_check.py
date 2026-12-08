"""Check a memo before it goes to court: the parts the law asks for, every article it cites,
the deadline, and memo-specific rules. Works on a memo Muin drafted or one the lawyer wrote."""
import re
from datetime import date

from .citations import check_citation, is_canceled
from .deadlines import RULES, appeal_deadline
from .memo_types import get_memo_type
from .rag import verify
from .text_utils import article_key, normalize

WORDS_PER_PAGE = 230  # Arabic at 16pt in the Word file, measured on a rendered memo

# numbering before a heading: digits, a letter with ")", or an ordinal word like "first"
NUMBERING = re.compile(r"^(?:\(?[0-9٠-٩]+\)?|[ء-ي]\)|اولا|ثانيا|ثالثا|رابعا|خامسا|سادسا|سابعا|ثامنا|تاسعا|عاشرا)\s*[-.:)]*\s*")

# a line that starts with one of these shows a form part is there even without a heading,
# like "المدعي: ..." at the top of a memo. Inside a sentence they mean nothing.
FORM_HINTS = {
    "بيانات الأطراف": ["المدعي", "المدعى عليه", "المعترض", "المستانف", "الملتمس", "المنذر", "المتدخل"],
    "بيانات الحكم المعترض عليه": ["الحكم رقم", "رقم الحكم", "صك الحكم", "الصك رقم"],
    "الختام": ["التوقيع", "مقدمه", "وتفضلوا", "والله الموفق"],
    "بيانات المطلوب إدخاله": ["المطلوب ادخاله"],
}
MIN_WORDS = {"model": 3, "form": 1}  # a heading with less under it is an empty part

LAW_WORDS = ("نظام", "اللائحه", "لائحه", "القواعد", "قواعد")
PLURAL = re.compile(r"(?:الماد(?:تين|تان)|المواد)\s+[^.\n]{0,80}")

REFERRAL = ["نحيل", "يحال", "نكتفي بما ورد", "ما ورد في مذكره الاعتراض", "ما ورد في لائحه الاعتراض",
            "مذكره الاستئناف"]

MASKED = re.compile(r"\[(?:الطرف|شخص|منشأة|مخفي|هوية|جوال|حساب|بريد|سجل|صك|قضية)_[^\]]+\]")


def heading_of(line, titles):
    """The part title this line is a heading for, or None."""
    text = normalize(line.strip())
    if not text or len(text.split()) > 7:
        return None
    text = NUMBERING.sub("", text)
    text = re.sub(r"[\s:.\-،]+$", "", text).strip()
    return titles.get(text)


def find_sections(text, memo_key):
    """[(part title, body text), ...] in the order they appear."""
    memo = get_memo_type(memo_key)
    titles = {}
    for p in memo["parts"]:
        for name in [p["title"]] + p["also"]:
            titles[normalize(name)] = p["title"]

    sections = []
    for line in text.split("\n"):
        title = heading_of(line, titles)
        if title:
            sections.append([title, []])
        elif sections:
            sections[-1][1].append(line)
    return [(title, "\n".join(lines).strip()) for title, lines in sections]


def parse_written_citations(text, articles):
    """Articles written in prose: the article number in digits or in words, then "from" and
    the law name -> [(law, number)]. Only laws that are in the files are read."""
    return read_written_citations(text, articles)[0]


def read_written_citations(text, articles):
    """(found, unread): unread are the citations that could not be checked, as written."""
    laws = {law for law, _ in articles}
    found = []
    unread = []
    pattern = r"الماد[ةه]\s+(?:رقم\s*)?(\(?\s*[\d٠-٩/]+\s*\)?|(?:[ء-ي]+\s+){1,6}?)\s*من\s+"
    for m in re.finditer(pattern, text):
        rest = text[m.end():]
        words = rest.split()
        law = None
        for n in range(min(12, len(words)), 0, -1):
            name = re.sub(r"[،,.:؛)]+$", "", " ".join(words[:n]))
            if normalize(name) in laws:
                law = name
                break
        as_written = (m.group(0) + " ".join(words[:6])).strip()
        if not law:
            unread.append(as_written)
            continue
        raw = m.group(1).strip()
        if re.search(r"[\d٠-٩]", raw):
            number = raw.strip("() ").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
        else:
            number = article_key("المادة " + raw)
        if number:
            found.append((law, number))
        else:
            unread.append(as_written)
    return found, unread


def check_parts(text, memo, sections):
    """Missing parts: a problem when the law asks for the part, a warning when it is only practice."""
    writers = {p["title"]: p["writer"] for p in memo["parts"]}
    found = {title for title, body in sections if len(body.split()) >= MIN_WORDS[writers[title]]}
    lines = [normalize(line.strip()) for line in text.split("\n")]
    for p in memo["parts"]:
        if p["title"] == "رأس المذكرة" or not p["required"] or p["title"] in found:
            continue
        hints = [normalize(w) for w in FORM_HINTS.get(p["title"], [])]
        if p["writer"] == "form" and any(line.startswith(h) for line in lines for h in hints):
            found.add(p["title"])

    missing = [p["title"] for p in memo["parts"]
               if p["required"] and p["title"] != "رأس المذكرة" and p["title"] not in found]
    problems, warnings = [], []
    must_have = memo.get("must_have", {})
    for title in missing:
        if title in must_have:
            problems.append(f"ناقص: {title} ({must_have[title]})")
        else:
            warnings.append(f"ناقص: {title} (عرف مهني، مو شرط نظامي)")
    return missing, problems, warnings


def check_articles(text, memo, articles):
    """Every article in the bracket form (with its quotes) and in prose. What cannot be read is reported."""
    check = verify(text, None, articles)
    problems = [p for p in check["problems"] if p != "الجواب بدون أي مادة"]
    warnings = []
    cited = {(normalize(c["law"]), c["article"]) for c in check["citations"]}

    written, unread = read_written_citations(text, articles)
    for citation in unread:
        if any(w in normalize(citation) for w in LAW_WORDS):
            problems.append(f"اسم النظام غير موجود في الملفات، فما انفحصت المادة: {citation}")
        else:
            warnings.append(f"ما عرفنا أي نظام أو أي مادة، فما انفحصت: {citation}")
    for m in PLURAL.finditer(text):
        warnings.append(f"استشهاد بأكثر من مادة ما انفحص، افحص كل مادة لحالها: {m.group(0).strip()}")

    for law, number in written:
        if (normalize(law), number) in cited:
            continue
        cited.add((normalize(law), number))
        result = check_citation(articles, law, number)
        if not result["found"]:
            problems.append(f"المادة {number} من {law} غير موجودة في الملف")
        elif is_canceled(result["status"]):
            problems.append(f"المادة {number} من {law} ملغاة")

    if not cited and memo["for_court"]:
        warnings.append("المذكرة ما فيها ولا مادة نظامية")
    return sorted(cited), problems, warnings


def check_rules(memo_key, sections):
    """Rules that apply to one kind of memo only."""
    problems, warnings = [], []
    if memo_key in ("cassation", "criminal_cassation"):
        reasons = " ".join(body for title, body in sections if title == "أسباب الاعتراض")
        if any(w in normalize(reasons) for w in REFERRAL):
            message = ("أسباب النقض محالة إلى مذكرة سابقة، والإحالة تجعل المذكرة خالية من الأسباب "
                       "(لائحة طرق الاعتراض م42)")
            if len(reasons.split()) < 150:
                problems.append(message)
            else:
                warnings.append(message + ": تأكد إن كل سبب مكتوب كامل هنا")
    if memo_key == "appeal":
        warnings.append("لا تقبل طلبات جديدة في الاستئناف (نظام المرافعات الشرعية م186): "
                        "تأكد إن الطلبات نفسها اللي في الدعوى")
    return problems, warnings


def check_deadline(memo, start_date, filing_date, commercial, urgent, abroad, holidays_file):
    problems, warnings = [], []
    rule = memo["deadline"]
    if not isinstance(rule, dict):
        if rule:
            warnings.append(f"الموعد: {rule}")
        return None, problems, warnings

    if start_date is None:
        problems.append("ما انحسبت المدة: أدخل تاريخ تسليم صورة الحكم أو التبليغ")
        return None, problems, warnings

    court = rule["commercial_court"] if commercial and "commercial_court" in rule else rule["court"]
    case_type = "urgent" if urgent and (court, "urgent") in RULES else "normal"
    if urgent and case_type == "normal":
        warnings.append("ما فيه مدة خاصة للمستعجل في هذا النوع، فانحسبت المدة العادية")
    deadline = appeal_deadline(start_date, court=court, case_type=case_type, abroad=abroad,
                               holidays_file=holidays_file)
    warnings += deadline["warnings"]
    if (filing_date or date.today()) > deadline["last_day"]:
        problems.append(f"انتهت المدة: آخر يوم كان {deadline['last_day']} ({deadline['last_day_hijri']})")
    return deadline, problems, warnings


def check_memo(text, memo_key, articles, start_date=None, filing_date=None, commercial=False,
               urgent=False, abroad=False, final=False, holidays_file=None):
    """final: the memo is ready to file, so a masked token left in it is a problem, not a warning.
    Anything that could not be checked is reported, never passed silently."""
    memo = get_memo_type(memo_key)
    sections = find_sections(text, memo_key)

    missing, problems, warnings = check_parts(text, memo, sections)
    cited, more_problems, more_warnings = check_articles(text, memo, articles)
    problems += more_problems
    warnings += more_warnings
    more_problems, more_warnings = check_rules(memo_key, sections)
    problems += more_problems
    warnings += more_warnings
    deadline, more_problems, more_warnings = check_deadline(memo, start_date, filing_date, commercial,
                                                            urgent, abroad, holidays_file)
    problems += more_problems
    warnings += more_warnings

    if MASKED.search(text):
        message = "فيه أسماء أو أرقام مخفية ما رجعت لأصلها"
        (problems if final else warnings).append(message)
    for item in memo["attachments"]:
        warnings.append(f"تأكد من إرفاق: {item}")

    return {
        "ok": not problems,
        "problems": problems,
        "warnings": warnings,
        "parts_found": [title for title, _ in sections],
        "missing_parts": missing,
        "citations": cited,
        "deadline": deadline,
        "pages": round(len(text.split()) / WORDS_PER_PAGE, 1),
    }
