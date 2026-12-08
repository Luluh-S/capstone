import json
import os
from datetime import datetime


def log_event(path, action, lawyer_id, case_id, details=""):
    """Adds one line to the log. The file is only appended to, never rewritten.
    Do not put unmasked personal data in details."""
    event = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "action": action,
        "lawyer_id": lawyer_id,
        "case_id": case_id,
        "details": details,
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())  # the log line is on disk before the action goes on


def read_events(path, case_id=None):
    if not os.path.exists(path):
        return []

    events = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                raise ValueError(f"{path} line {n}: broken log line, check the file before using it")

    if case_id:
        events = [e for e in events if e.get("case_id") == case_id]
    return events
