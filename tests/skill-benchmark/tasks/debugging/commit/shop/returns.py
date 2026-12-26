from datetime import datetime, time, timedelta, timezone

RETURN_DAYS = 30


def can_return(order, moment):
    """Whether products of this order can still be sent back at this moment, a datetime with a time zone."""
    placed = datetime.fromisoformat(order["created_at"])
    deadline = datetime.combine(placed.date() + timedelta(days=RETURN_DAYS), time(), timezone.utc)
    return moment <= deadline
