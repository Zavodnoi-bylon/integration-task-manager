"""Moscow morning slots and stable identities for review reminders."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")
REMINDER_HOUR = 11
REVIEW_GRACE = timedelta(days=1)
REMINDER_TYPE = "author_review_reminder"


def next_review_morning(after: datetime) -> datetime:
    if after.tzinfo is None:
        raise ValueError("after must be timezone-aware")
    local = after.astimezone(MOSCOW)
    slot = datetime.combine(local.date(), time(REMINDER_HOUR), tzinfo=MOSCOW)
    if slot <= local:
        slot += timedelta(days=1)
    return slot


def first_review_reminder(review_started_at: datetime) -> datetime:
    return next_review_morning(review_started_at + REVIEW_GRACE)


def following_review_morning(sent_at: datetime) -> datetime:
    if sent_at.tzinfo is None:
        raise ValueError("sent_at must be timezone-aware")
    tomorrow = sent_at.astimezone(MOSCOW).date() + timedelta(days=1)
    return datetime.combine(tomorrow, time(REMINDER_HOUR), tzinfo=MOSCOW)


def review_reminder_key(ticket_id: int, cycle: int, due_at: datetime) -> str:
    day = due_at.astimezone(MOSCOW).date().isoformat()
    return f"ticket:{ticket_id}:review:{cycle}:reminder:{day}"
