from datetime import date

from muin_tools.deadlines import appeal_deadline
from muin_tools.reminders import appeal_event, due_reminders

TODAY = date(2026, 12, 1)


def make_events():
    return [
        {"title": "جلسة قضية أ", "date": "2026-12-04", "approved": True},    # 3 days left
        {"title": "جلسة قضية ب", "date": "2026-12-11", "approved": True},    # 10 days, too early
        {"title": "مهلة قضية ج", "date": "2026-12-01", "approved": True},    # today
        {"title": "مهلة قضية د", "date": "2026-11-28", "approved": True},    # passed
        {"title": "غير معتمد", "date": "2026-12-04", "approved": False},     # not approved
        {"title": "منتهية", "date": "2026-11-20", "approved": True, "done": True},
    ]


def test_only_approved_events_in_the_window_come_back():
    titles = [r["title"] for r in due_reminders(make_events(), TODAY)]
    assert titles == ["مهلة قضية د", "مهلة قضية ج", "جلسة قضية أ"]


def test_status_and_days_left():
    result = {r["title"]: r for r in due_reminders(make_events(), TODAY)}
    assert result["جلسة قضية أ"]["days_left"] == 3
    assert result["جلسة قضية أ"]["status"] == "قريب"
    assert result["مهلة قضية ج"]["status"] == "اليوم"
    assert result["مهلة قضية د"]["status"] == "فات"
    assert result["مهلة قضية د"]["days_left"] == -3


def test_custom_days_before():
    titles = [r["title"] for r in due_reminders(make_events(), TODAY, days_before=(10,))]
    assert "جلسة قضية ب" in titles
    assert "جلسة قضية أ" not in titles


def test_hijri_event_dates_work():
    events = [{"title": "جلسة", "date": "1447/12/19", "approved": True}]  # 2026-06-05
    result = due_reminders(events, date(2026, 6, 2))
    assert result[0]["days_left"] == 3


def test_appeal_event_waits_for_lawyer_approval():
    event = appeal_event("قضية أ", "2026-12-02")
    assert event["approved"] is False
    assert event["date"] == appeal_deadline("2026-12-02")["last_day"].isoformat()
    assert "قضية أ" in event["title"]


def test_one_bad_event_does_not_hide_the_others():
    events = [
        {"title": "تاريخ خطأ", "date": "bad", "approved": True},
        {"title": "جلسة غدا", "date": "2026-12-02", "approved": True},
    ]
    result = {r["title"]: r for r in due_reminders(events, TODAY)}
    assert result["جلسة غدا"]["status"] == "قريب"
    assert result["تاريخ خطأ"]["status"] == "تاريخ غير صحيح"
