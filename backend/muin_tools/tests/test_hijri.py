from datetime import date

import pytest

from muin_tools.hijri import to_date, to_gregorian, to_hijri

# Official pairs printed on government sites:
# Umm al-Qura gazette: 1447-12-19 = 05-06-2026
# Bureau of Experts (Basic Law of Governance): 1412/08/27 = 01/03/1992


def test_hijri_to_gregorian_official_pairs():
    assert to_gregorian("1447/12/19") == date(2026, 6, 5)
    assert to_gregorian("1412/08/27") == date(1992, 3, 1)


def test_gregorian_to_hijri_official_pairs():
    assert to_hijri(date(2026, 6, 5)) == "1447/12/19"
    assert to_hijri("1992-03-01") == "1412/08/27"


def test_other_ways_of_writing_the_same_hijri_date():
    assert to_gregorian("19/12/1447") == date(2026, 6, 5)
    assert to_gregorian("١٤٤٧/١٢/١٩") == date(2026, 6, 5)
    assert to_gregorian("1447/12/19 هـ") == date(2026, 6, 5)
    assert to_gregorian("1447-12-19") == date(2026, 6, 5)


def test_to_date_detects_the_calendar_from_the_year():
    assert to_date("1447/12/19") == date(2026, 6, 5)
    assert to_date("2026-06-05") == date(2026, 6, 5)
    assert to_date("05/06/2026") == date(2026, 6, 5)
    assert to_date(date(2026, 6, 5)) == date(2026, 6, 5)


def test_bad_dates_raise_an_error():
    with pytest.raises(ValueError):
        to_gregorian("1447/13/01")
    with pytest.raises(ValueError):
        to_date("not a date")


from hypothesis import given
from hypothesis import strategies as st


@given(st.dates(min_value=date(1937, 3, 14), max_value=date(2077, 11, 16)))
def test_any_day_goes_to_hijri_and_back(day):
    assert to_gregorian(to_hijri(day)) == day


# ---------- month written as a name ----------

MONTHS = [
    (1, "محرم"), (2, "صفر"), (3, "ربيع الأول"), (4, "ربيع الآخر"), (5, "جمادى الأولى"),
    (6, "جمادى الآخرة"), (7, "رجب"), (8, "شعبان"), (9, "رمضان"), (10, "شوال"),
    (11, "ذو القعدة"), (12, "ذو الحجة"),
]


def test_month_name_official_pairs():
    assert to_gregorian("19 ذو الحجة 1447") == date(2026, 6, 5)
    assert to_gregorian("27 شعبان 1412") == date(1992, 3, 1)


def test_every_month_name():
    for number, name in MONTHS:
        assert to_gregorian(f"1 {name} 1447") == to_gregorian(f"1447/{number:02d}/01"), name


def test_other_ways_of_writing_month_names():
    same = date(2026, 6, 5)
    assert to_gregorian("19 ذي الحجة 1447هـ") == same
    assert to_gregorian("١٩ ذو الحجة ١٤٤٧ هـ") == same
    assert to_gregorian("الجمعة 19 ذو الحجة 1447 هـ") == same
    assert to_gregorian("19 ذو الحجّة 1447") == same
    assert to_gregorian("1447 ذو الحجة 19") == same
    assert to_gregorian("5 ربيع الثاني 1447") == to_gregorian("1447/04/05")
    assert to_gregorian("5 ربيع أول 1447") == to_gregorian("1447/03/05")
    assert to_gregorian("5 جمادى الثانية 1447") == to_gregorian("1447/06/05")
    assert to_gregorian("5 جمادي الاولى 1447") == to_gregorian("1447/05/05")


def test_month_name_works_everywhere_a_date_is_used():
    assert to_date("19 ذو الحجة 1447") == date(2026, 6, 5)


def test_bad_month_name_dates_raise():
    with pytest.raises(ValueError):
        to_gregorian("19 شهر غلط 1447")
    with pytest.raises(ValueError):
        to_gregorian("ذو الحجة 1447")       # no day
    with pytest.raises(ValueError):
        to_date("5 ذو الحجة 2026")           # hijri month with a gregorian year
    with pytest.raises(ValueError):
        to_gregorian("31 ذو الحجة 1447")     # hijri months have 29 or 30 days
