from datetime import date

import pytest

from muin_tools.deadlines import appeal_deadline, load_holidays
from muin_tools.hijri import to_gregorian

# Expected days are counted by hand from the law text:
# - Commercial Courts Law, Art. 79: 30 days, or 10 for jurisdiction and urgent cases,
#   from the date set for delivering the judgment copy.
# - Law of Procedure before Sharia Courts, Art. 22: the start day is not counted,
#   and a deadline that ends on an official holiday moves to the next working day.
# - Same law, Art. 21: 60 more days for someone living outside Saudi Arabia.
# - Insurance committees rules, Art. 27 and 31: 30 days from the day after notification.
# Weekend in Saudi Arabia: Friday and Saturday.
# 2026-12-01 is a Tuesday.


def test_normal_case_30_days():
    result = appeal_deadline("2026-12-01")
    assert result["last_day"] == date(2026, 12, 31)  # Thursday, a working day
    assert result["days"] == 30
    assert result["moved_for_holiday"] is False


def test_last_day_on_friday_moves_to_sunday():
    result = appeal_deadline("2026-12-02")  # +30 = Friday 2027-01-01
    assert result["last_day"] == date(2027, 1, 3)
    assert result["moved_for_holiday"] is True


def test_urgent_case_10_days():
    result = appeal_deadline("2026-12-01", case_type="urgent")  # +10 = Friday 12-11
    assert result["days"] == 10
    assert result["last_day"] == date(2026, 12, 13)


def test_jurisdiction_case_10_days():
    result = appeal_deadline("2026-12-01", case_type="jurisdiction")
    assert result["days"] == 10


def test_official_holiday_from_file(tmp_path):
    holidays = tmp_path / "holidays.txt"
    holidays.write_text("# official holidays\n2026-12-31\n", encoding="utf-8")
    result = appeal_deadline("2026-12-01", holidays_file=str(holidays))
    # Thu 12-31 holiday, Fri and Sat weekend, so Sunday
    assert result["last_day"] == date(2027, 1, 3)


def test_living_outside_saudi_adds_60_days():
    result = appeal_deadline("2026-12-01", abroad=True)
    assert result["days"] == 90
    assert result["last_day"] == date(2027, 3, 1)  # Monday


def test_hijri_start_date():
    result = appeal_deadline("1447/12/19")  # = Friday 2026-06-05, +30 = Sunday 2026-07-05
    assert result["last_day"] == date(2026, 7, 5)


def test_insurance_committee_30_days_from_day_after_notification():
    result = appeal_deadline("2026-12-01", court="insurance")
    assert result["last_day"] == date(2026, 12, 31)


def test_result_shows_its_legal_sources():
    result = appeal_deadline("2026-12-01")
    sources = " ".join(result["articles"])
    assert "نظام المحاكم التجارية" in sources and "79" in sources
    assert "نظام المرافعات الشرعية" in sources and "22" in sources

    result = appeal_deadline("2026-12-01", court="insurance")
    sources = " ".join(result["articles"])
    assert "التأمينية" in sources and "27" in sources


def test_hijri_last_day_matches_gregorian_last_day():
    result = appeal_deadline("2026-12-02")
    assert to_gregorian(result["last_day_hijri"]) == result["last_day"]


def test_warning_when_no_holidays_file():
    result = appeal_deadline("2026-12-01")
    assert any("العطل" in w for w in result["warnings"])


def test_load_holidays_skips_comments_and_blank_lines(tmp_path):
    f = tmp_path / "h.txt"
    f.write_text("# eid\n\n2026-03-20\n1447/12/10\n", encoding="utf-8")
    assert load_holidays(str(f)) == {date(2026, 3, 20), to_gregorian("1447/12/10")}


def test_unknown_court_or_case_type_raises():
    with pytest.raises(ValueError):
        appeal_deadline("2026-12-01", court="labor")
    with pytest.raises(ValueError):
        appeal_deadline("2026-12-01", case_type="fast")
    with pytest.raises(ValueError):
        appeal_deadline("2026-12-01", court="insurance", case_type="urgent")


def test_holidays_file_that_does_not_exist_stops_the_calculation():
    # a wrong path must not quietly fall back to weekends only
    with pytest.raises(FileNotFoundError):
        appeal_deadline("2026-12-01", holidays_file="no_such_folder/holidays.txt")


def test_bad_line_in_holidays_file_names_the_line(tmp_path):
    f = tmp_path / "h.txt"
    f.write_text("2026-03-20\nnot a date\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        load_holidays(str(f))


def test_start_date_with_month_name():
    assert appeal_deadline("19 ذو الحجة 1447")["last_day"] == date(2026, 7, 5)


# ---------- deadlines for the memos (general courts, cassation, review, criminal) ----------

def test_general_court_appeal_is_30_days_and_10_when_urgent():
    normal = appeal_deadline("2026-11-01", court="general")
    urgent = appeal_deadline("2026-11-01", court="general", case_type="urgent")
    assert normal["days"] == 30 and urgent["days"] == 10
    assert any("المادة 187" in a for a in normal["articles"])


def test_cassation_is_30_days_and_15_when_urgent():
    assert appeal_deadline("2026-11-01", court="cassation")["days"] == 30
    assert appeal_deadline("2026-11-01", court="cassation", case_type="urgent")["days"] == 15


def test_review_petition_and_cassation_reply():
    assert appeal_deadline("2026-11-01", court="review")["days"] == 30
    assert appeal_deadline("2026-11-01", court="cassation_reply")["days"] == 10


def test_criminal_appeal_warns_about_counting():
    result = appeal_deadline("2026-11-01", court="criminal")
    assert result["days"] == 30
    assert any("الإجراءات الجزائية" in w for w in result["warnings"])
    abroad = appeal_deadline("2026-11-01", court="criminal", abroad=True)
    assert abroad["days"] == 30            # no 60 days added without an article that says so
