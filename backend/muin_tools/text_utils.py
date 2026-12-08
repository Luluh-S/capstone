import re

# harakat, shadda, sukun, dagger alef and Quran marks (letters are not in these ranges)
DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalize(text):
    """Remove diacritics and tatweel, unify letter forms, convert digits."""
    text = DIACRITICS.sub("", text or "").replace("ـ", "")
    text = re.sub("[إأآٱ]", "ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و")
    text = text.translate(ARABIC_DIGITS)
    return " ".join(text.split())


def clean(text):
    """normalize + drop punctuation, for comparing quotes"""
    return " ".join(re.sub(r"[^\w\s]", " ", normalize(text)).split())


# ---------- article numbers written in words ----------

UNITS = {
    "اولي": 1, "اول": 1, "حاديه": 1, "حادي": 1, "واحد": 1,
    "ثانيه": 2, "ثاني": 2, "ثالثه": 3, "ثالث": 3, "رابعه": 4, "رابع": 4, "اربعه": 4,
    "خامسه": 5, "خامس": 5, "سادسه": 6, "سادس": 6, "سابعه": 7, "سابع": 7,
    "ثامنه": 8, "ثامن": 8, "تاسعه": 9, "تاسع": 9, "عاشره": 10, "عاشر": 10,
}
TEENS = {"عشره", "عشر"}
TENS = {
    "عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "اربعون": 40, "اربعين": 40,
    "خمسون": 50, "خمسين": 50, "ستون": 60, "ستين": 60, "سبعون": 70, "سبعين": 70,
    "ثمانون": 80, "ثمانين": 80, "تسعون": 90, "تسعين": 90,
}
HUNDREDS = {"مايه": 100, "مائه": 100, "مئه": 100, "مائتين": 200, "مئتين": 200, "مائتان": 200, "مئتان": 200}
for i, w in enumerate(["ثلاث", "اربع", "خمس", "ست", "سبع", "ثمان", "تسع"], start=3):
    for h in ("مائه", "مئه", "مايه"):
        HUNDREDS[w + h] = i * 100


def word_value(word):
    for w in (word, word[1:] if word.startswith("و") else word):
        base = w[2:] if w.startswith("ال") else w
        if base in UNITS:
            return UNITS[base]
        if base in TEENS:
            return 10
        if base in TENS:
            return TENS[base]
        if base in HUNDREDS:
            return HUNDREDS[base]
    return None


def read_number(tokens):
    """Reads the number at the start of tokens and stops at the first word that is not part of it.
    Returns (number, how many tokens were used)."""
    number = 0
    used = 0
    for token in tokens:
        if token.isdigit():
            if number:
                break
            number = int(token)
            used += 1
            break
        if token in ("رقم", "بعد"):
            used += 1
            continue
        value = word_value(token)
        if value is None:
            break
        number += value
        used += 1
    return number, used


def article_key(label):
    """'المادة الحادية والثلاثون بعد المائة:' -> '131'
    'المادة العاشرة (بدل السكن)' -> '10'
    '( المادة العاشرة مكرر )' -> '10 مكرر'
    'جدول المخالفات رقم ( 1 )' -> None, because it is not an article"""
    text = normalize(label)
    tokens = re.findall(r"[ء-ي]+|\d+", text)

    if "الماده" in tokens or "ماده" in tokens:
        # the number comes right after the word "المادة"
        start = tokens.index("الماده") if "الماده" in tokens else tokens.index("ماده")
        rest = tokens[start + 1:]
        number, used = read_number(rest)
    else:
        # no "المادة": accept it only if the label is just a number, like "( التاسعة عشرة مكرر )"
        rest = [t for t in tokens if not t.startswith("مكرر")]
        number, used = read_number(rest)
        if used != len(rest) or not rest[0:1] or rest[0].isdigit():
            return None
        rest = tokens

    if number == 0:
        return None

    # "مكرر", "مكررا", "مكرر2" right after the number
    suffix = ""
    after = rest[used:used + 2]
    if after and after[0].startswith("مكرر"):
        extra = after[0][len("مكرر"):].strip("ا")
        if not extra and len(after) > 1 and after[1].isdigit():
            extra = after[1]
        suffix = " مكرر" + extra

    return f"{number}{suffix}"


def lawyer_article_key(number):
    """What the lawyer typed: 79, '79', '1/2', '10 مكرر', 'المادة العاشرة مكرر'"""
    text = normalize(str(number))
    if re.fullmatch(r"\d+(/\d+)?", text):
        return text
    return article_key(text) or text
