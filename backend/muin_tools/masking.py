import re

PARTY_LETTERS = ["أ", "ب", "ج", "د", "هـ", "و", "ز", "ح", "ط", "ي"]
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

# numbers that come after a keyword (checked first)
KEYWORD_NUMBERS = [
    ("سجل", r"(?:السجل التجاري|سجل تجاري|س\s?\.\s?ت)\s*(?:رقم|برقم)?\s*[:\(]?\s*(\d{10})"),
    ("صك", r"(?:الصك|صك|صكوك)\s*(?:رقم|برقم)?\s*[:\(]?\s*(\d{5,14})"),
    ("قضية", r"(?:القضية|الدعوى|قضية|دعوى)\s*(?:رقم|برقم)\s*[:\(]?\s*(\d{4,14})"),
]
# numbers we know by their shape. OCR text often has spaces or dashes inside them.
SHAPES = [
    ("حساب", r"(?i)(?<![A-Z0-9])(SA\d{2}(?:[\s-]?\d{4}){5})(?![0-9])"),
    ("بريد", r"([\w.+-]+@[\w-]+\.[\w.]+)"),
    ("جوال", r"(?<![\d+])((?:\+966|00966|966|0)[\s-]?5(?:[\s-]?\d){8})(?!\d)"),
    ("هوية", r"(?<!\d)([12]\d{9})(?!\d)"),
]
ORG_STOP = {"ذات", "المحدودة", "بمبلغ", "بموجب", "بتاريخ", "رقم", "برقم", "ضد", "التي", "الذي", "في",
            "على", "عن", "من", "الى", "إلى", "لصالح", "مستحقة", "سجل", "هوية", "مع", "لدى"}
TITLES = ("السيد", "السيدة", "المواطن", "المواطنة", "المدعو", "المدعوة")
PERSON_STOP = ORG_STOP | {"حضر", "وحضر", "بصفته", "بصفتها", "الساكن", "والمقيم", "المقيم", "وكيلا",
                          "وكيل", "المدعي", "المدعى", "عليه", "و"}
ARABIC_WORD = r"[ء-ي]+"


def names_after(text, start_words, stop_words, max_words, stop_at_waw):
    """Words that follow 'شركة' or 'السيد' until punctuation, a stop word or max_words."""
    names = []
    pattern = r"(?<![ء-ي])(?:" + "|".join(start_words) + r")\s+"
    for m in re.finditer(pattern, text):
        words = []
        for w in re.finditer(ARABIC_WORD + r"|[^\sء-ي]", text[m.end():]):
            word = w.group()
            if not re.fullmatch(ARABIC_WORD, word) or word in stop_words or len(words) == max_words:
                break
            if stop_at_waw and words and word.startswith("و") and len(word) > 2:
                break
            words.append(word)
        if words:
            names.append(" ".join(words))
    return sorted(set(names), key=len, reverse=True)


def find_organizations(text):
    """'مؤسسة الضوء للتوريد بمبلغ ...' -> 'الضوء للتوريد'.
    Whole word only: "الشركة" alone is a common noun, not a name."""
    return names_after(text, ("شركة", "مؤسسة"), ORG_STOP, 4, stop_at_waw=True)


def find_titled_people(text):
    """'السيد محمد بن عبدالله بن فهد العتيبي بموجب' -> the 6 name words"""
    return names_after(text, TITLES, PERSON_STOP, 7, stop_at_waw=False)


def mask(text, parties=None, extra=None, mapping=None):
    """Hide personal data. Returns (masked text, {token: original}).
    parties: names of the case parties. extra: words the lawyer highlighted by hand.
    mapping: the mapping from an earlier document of the same case, so tokens stay the same."""
    mapping = dict(mapping or {})
    tokens = {}   # (kind, value) -> token, so the same person gets the same token
    counts = {}
    for token, value in mapping.items():
        kind = token.strip("[]").rsplit("_", 1)[0]
        tokens[(kind, " ".join(value.split()))] = token
        counts[kind] = counts.get(kind, 0) + 1

    def token_for(kind, value):
        key = (kind, " ".join(value.split()))
        if key not in tokens:
            counts[kind] = counts.get(kind, 0) + 1
            n = counts[kind]
            if kind == "الطرف" and n <= len(PARTY_LETTERS):
                tokens[key] = f"[{kind}_{PARTY_LETTERS[n - 1]}]"
            else:
                tokens[key] = f"[{kind}_{n}]"
        return tokens[key]

    def replace_pattern(text, pattern, kind):
        # match on a copy with English digits, then cut the original text at the same places
        # (one Arabic digit is one English digit, so the positions are the same)
        plain = text.translate(ARABIC_DIGITS)
        parts = []
        last = 0
        for m in re.finditer(pattern, plain):
            start, end = m.span(1)
            value = text[start:end].strip()
            token = token_for(kind, value)
            if token not in mapping:
                mapping[token] = value
            parts.append(text[last:start])
            parts.append(token)
            last = end
        parts.append(text[last:])
        return "".join(parts)

    def replace_name(text, name, kind):
        # the words of the name with any spaces or new lines between them
        words = [re.escape(w) for w in name.split()]
        return replace_pattern(text, "(" + r"\s+".join(words) + ")", kind)

    parties = [name.strip() for name in parties or [] if name.strip()]
    for name in sorted(parties, key=len, reverse=True):
        text = replace_name(text, name, "الطرف")
    for value in sorted(extra or [], key=len, reverse=True):
        if value.strip():
            text = replace_name(text, value, "مخفي")

    for kind, pattern in KEYWORD_NUMBERS + SHAPES:
        text = replace_pattern(text, pattern, kind)
    for name in find_organizations(text):
        text = replace_name(text, name, "منشأة")
    for name in find_titled_people(text):
        text = replace_name(text, name, "شخص")

    return text, mapping


def unmask(text, mapping):
    for token in sorted(mapping, key=len, reverse=True):
        text = text.replace(token, mapping[token])
    return text
