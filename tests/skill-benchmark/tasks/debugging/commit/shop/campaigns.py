CAMPAIGNS = {
    "spring": {"start": "2026-03-01", "end": "2026-05-31", "percent": 10},
    "winter": {"start": "2026-12-01", "end": "2026-12-24", "percent": 15},
}


def is_active(name, moment):
    """Whether a campaign runs at this moment, such as "2026-03-01T10:00:00+00:00"."""
    campaign = CAMPAIGNS[name]
    return not (moment < campaign["start"] or moment > campaign["end"])
