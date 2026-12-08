from datetime import timedelta

from .hijri import to_date, to_hijri

WEEKEND = (4, 5)  # Friday, Saturday
ABROAD_DAYS = 60

# (court, case type) -> (days, legal source)
RULES = {
    ("commercial", "normal"): (30, "نظام المحاكم التجارية، المادة 79 فقرة 1"),
    ("commercial", "urgent"): (10, "نظام المحاكم التجارية، المادة 79 فقرة 2"),
    ("commercial", "jurisdiction"): (10, "نظام المحاكم التجارية، المادة 79 فقرة 2"),
    ("insurance", "normal"): (30, "قواعد وإجراءات عمل لجان الفصل في المنازعات والمخالفات التأمينية، المادتان 27 و31"),
    ("general", "normal"): (30, "نظام المرافعات الشرعية، المادة 187"),
    ("general", "urgent"): (10, "نظام المرافعات الشرعية، المادة 187"),
    ("cassation", "normal"): (30, "نظام المرافعات الشرعية، المادة 194"),
    ("cassation", "urgent"): (15, "نظام المرافعات الشرعية، المادة 194"),
    ("cassation_reply", "normal"): (10, "اللائحة التنفيذية لطرق الاعتراض على الأحكام، المادة 43"),
    ("review", "normal"): (30, "نظام المرافعات الشرعية، المادة 201"),
    ("criminal", "normal"): (30, "نظام الإجراءات الجزائية، المادة 194"),
    ("criminal_cassation", "normal"): (30, "نظام الإجراءات الجزائية، المادة 199"),
}

# courts that follow the counting rules of the Sharia Procedure Law
PROCEDURE_LAW_COURTS = ("commercial", "general", "cassation", "cassation_reply", "review")

# how the days are counted for each court
PROCEDURE_LAW_COUNTING = [
    "نظام المرافعات الشرعية، المادة 22: لا يحسب يوم البداية، وإذا صادف آخر الموعد عطلة رسمية امتد إلى أول يوم عمل",
    "نظام المرافعات الشرعية، المادة 8: المدد تحسب بتقويم أم القرى",
]
COUNTING = {
    **{court: PROCEDURE_LAW_COUNTING for court in PROCEDURE_LAW_COURTS},
    "criminal": [],
    "criminal_cassation": [],
    "insurance": [
        "قواعد لجان المنازعات التأمينية، المادة 42: لا يحسب يوم البداية، والعطلة تمد الموعد، والمواعيد بالتقويم الميلادي",
    ],
}


def load_holidays(path):
    """One date per line (hijri or gregorian). Lines starting with # are notes."""
    holidays = set()
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                holidays.add(to_date(line))
            except ValueError:
                raise ValueError(f"{path} line {n}: not a date: {line}")
    return holidays


def appeal_deadline(start_date, court="commercial", case_type="normal", abroad=False, holidays_file=None):
    """start_date: the day the judgment copy was delivered (courts), the day the decision
    was notified (insurance committees), or the day of knowing the reason (review petition).
    court: commercial, insurance, general, cassation, cassation_reply, review,
    criminal or criminal_cassation."""
    if (court, case_type) not in RULES:
        raise ValueError(f"no rule for court={court}, case_type={case_type}")

    days, source = RULES[(court, case_type)]
    articles = [source] + COUNTING[court]
    warnings = ["تاريخ البداية لازم يتأكد منه المحامي من الصك أو التبليغ"]

    if court.startswith("criminal"):
        warnings.append("ما لقينا مادة في نظام الإجراءات الجزائية تحدد طريقة حساب المدة، "
                        "فالحساب هنا بدون يوم البداية وتتخطى العطلة، وراجعه")

    if abroad and court in PROCEDURE_LAW_COURTS:
        days += ABROAD_DAYS
        articles.append("نظام المرافعات الشرعية، المادة 21: تضاف 60 يوماً لمن إقامته خارج المملكة")
    elif abroad and court == "insurance":
        warnings.append("لم تضف مدة المقيم خارج المملكة، راجع المادة 43 من قواعد اللجان التأمينية")
    elif abroad:
        warnings.append("لم تضف مدة المقيم خارج المملكة، لأننا ما لقينا مادة تضيفها في هذا النوع")

    holidays = set()
    if holidays_file:
        # a wrong path raises FileNotFoundError, we do not fall back to weekends only
        holidays = load_holidays(holidays_file)
    else:
        warnings.append("لم يحمّل ملف العطل الرسمية، فالحساب يتخطى الجمعة والسبت فقط")

    # the start day is not counted, so the last day is start + days
    start = to_date(start_date)
    last_day = start + timedelta(days=days)

    moved = False
    while last_day.weekday() in WEEKEND or last_day in holidays:
        last_day += timedelta(days=1)
        moved = True

    return {
        "start": start,
        "days": days,
        "last_day": last_day,
        "last_day_hijri": to_hijri(last_day),
        "moved_for_holiday": moved,
        "articles": articles,
        "warnings": warnings,
    }
