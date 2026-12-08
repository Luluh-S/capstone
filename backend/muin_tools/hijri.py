import re
from datetime import date

from hijridate import Gregorian, Hijri  # Umm al-Qura calendar

from .text_utils import normalize

# month names after normalize(): no hamza, ى -> ي, ة -> ه
NOT_A_LETTER = r"(?<![ء-ي])"
MONTH_NAMES = [
    (1, r"محرم"),
    (2, r"صفر"),
    (3, r"ربيع\s+(?:ال)?اول"),
    (4, r"ربيع\s+(?:ال)?(?:ثاني|اخر)"),
    (5, r"جمادي\s+(?:ال)?(?:اولي|اول)"),
    (6, r"جمادي\s+(?:ال)?(?:ثانيه|اخره|ثاني|اخر)"),
    (7, r"رجب"),
    (8, r"شعبان"),
    (9, r"رمضان"),
    (10, r"شوال"),
    (11, r"ذ[وي]\s+القعده"),
    (12, r"ذ[وي]\s+الحجه"),
]


def find_month(text):
    """'19 ذو الحجة 1447' -> 12. None if no month name is written."""
    text = normalize(text)
    found = [number for number, name in MONTH_NAMES if re.search(NOT_A_LETTER + name, text)]
    if len(found) > 1:
        raise ValueError(f"more than one month name in: {text}")
    return found[0] if found else None


def split_date(text):
    """'1447/12/19', '19/12/1447', '١٤٤٧/١٢/١٩ هـ', '19 ذو الحجة 1447' -> (1447, 12, 19)"""
    text = normalize(str(text))
    numbers = [int(n) for n in re.findall(r"\d+", text)]

    month = find_month(text)
    if month:
        # only the day and the year are numbers, the year is the big one
        if len(numbers) != 2 or max(numbers) <= 31:
            raise ValueError(f"not a date: {text}")
        return max(numbers), month, min(numbers)

    if len(numbers) != 3:
        raise ValueError(f"not a date: {text}")
    a, b, c = numbers
    if a > 31:
        return a, b, c  # year first
    return c, b, a      # day first


def to_gregorian(hijri_text):
    year, month, day = split_date(hijri_text)
    try:
        g = Hijri(year, month, day).to_gregorian()
    except Exception:
        raise ValueError(f"not a valid hijri date: {hijri_text}")
    return date(g.year, g.month, g.day)


def to_hijri(gregorian):
    d = to_date(gregorian)
    h = Gregorian(d.year, d.month, d.day).to_hijri()
    return f"{h.year}/{h.month:02d}/{h.day:02d}"


def to_date(value):
    """Any date we get (hijri or gregorian, text or date) -> datetime.date"""
    if isinstance(value, date):
        return value

    # a hijri month name means a hijri date, even if the year looks gregorian
    if find_month(str(value)):
        return to_gregorian(value)

    year, month, day = split_date(value)
    if year >= 1900:
        return date(year, month, day)
    if 1300 <= year < 1600:
        return to_gregorian(value)
    raise ValueError(f"unknown year in date: {value}")
