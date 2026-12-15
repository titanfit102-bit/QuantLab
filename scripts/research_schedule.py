"""Translate an accepted GitHub schedule event into a durable UTC slot."""

from datetime import timedelta

PRIMARY = "26 6 * * 2"
BACKUP = "43 6 * * 3"
WINDOW = timedelta(hours=2)


def slot(cron, created, now):
    if cron == PRIMARY:
        weekday, minute = 1, 26
    elif cron == BACKUP:
        weekday, minute = 2, 43
    else:
        return None
    start = now.replace(hour=6, minute=minute, second=0, microsecond=0)
    if now.weekday() != weekday or not start <= created <= now < start + WINDOW:
        return None
    return {
        "scheduled_slot": start.isoformat(),
        "schedule_week": (start.date() - timedelta(days=weekday)).isoformat(),
    }
