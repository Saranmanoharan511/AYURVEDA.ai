import calendar as cal
import time
from datetime import date, timedelta


def unique_reason(prefix: str = "Booking smoke", run_tag=None) -> str:
    suffix = int(time.time() * 1000)
    if run_tag is not None:
        return f"{run_tag.tag} {prefix} {suffix}"
    return f"{prefix} {suffix}"


def future_booking_date(days_ahead_min: int = 30, days_ahead_max: int = 330) -> str:
    span = days_ahead_max - days_ahead_min + 1
    offset = days_ahead_min + (int(time.time() * 1000) % span)
    return (date.today() + timedelta(days=offset)).isoformat()


def booking_payload(
    reason: str,
    description: str | None = None,
    scheduled_date: str | None = None,
    session: str | None = None,
) -> dict:
    payload = {"reason": reason}
    if description is not None:
        payload["description"] = description
    if scheduled_date is not None:
        payload["scheduled_date"] = scheduled_date
    if session is not None:
        payload["session"] = session
    return payload


def ui_booking_slot(occupied: set[tuple[str, str]] | None = None, run_tag=None) -> dict:
    occupied = occupied or set()
    today = date.today()
    last_day = cal.monthrange(today.year, today.month)[1]
    sessions = ["MORNING", "AFTERNOON"]

    for offset in range(1, last_day - today.day + 1):
        chosen = today + timedelta(days=offset)
        date_key = chosen.isoformat()
        for session in sessions:
            if (date_key, session) not in occupied:
                description = "Automated UI smoke booking"
                if run_tag is not None:
                    description = run_tag.note(description)
                return {
                    "date_key": date_key,
                    "day": chosen.day,
                    "session": session,
                    "reason": unique_reason("UI smoke booking", run_tag),
                    "description": description,
                }

    raise RuntimeError("No available booking slot in the current month")
