from .deadlines import appeal_deadline
from .hijri import to_date


def due_reminders(events, today, days_before=(7, 3, 1, 0)):
    """events: [{"title", "date", "approved", "done"(optional)}]
    Returns the events to remind about today: the ones exactly days_before away,
    today's, and the ones that passed and are not done. Only lawyer-approved events."""
    today = to_date(today)
    reminders = []

    for event in events:
        if not event.get("approved") or event.get("done"):
            continue

        try:
            days_left = (to_date(event["date"]) - today).days
        except (KeyError, ValueError):
            reminders.append({"title": event.get("title", "بدون عنوان"), "date": event.get("date"),
                              "days_left": None, "status": "تاريخ غير صحيح"})
            continue

        if days_left < 0:
            status = "فات"
        elif days_left == 0:
            status = "اليوم"
        elif days_left in days_before:
            status = "قريب"
        else:
            continue

        reminders.append({
            "title": event["title"],
            "date": event["date"],
            "days_left": days_left,
            "status": status,
        })

    # bad dates first so the lawyer fixes them, then the nearest
    reminders.sort(key=lambda r: -999999 if r["days_left"] is None else r["days_left"])
    return reminders


def appeal_event(case_title, start_date, **deadline_options):
    """Turns the appeal deadline into an event. It stays unapproved until the lawyer checks it."""
    result = appeal_deadline(start_date, **deadline_options)
    return {
        "title": f"آخر يوم للاستئناف: {case_title}",
        "date": result["last_day"].isoformat(),
        "approved": False,
        "sources": result["articles"],
    }
