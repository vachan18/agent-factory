class NotFound(Exception):
    """Answered with 404."""


class Forbidden(Exception):
    """Answered with 403."""


class Invalid(Exception):
    """Answered with 400."""


class Conflict(Exception):
    """Answered with 409."""
