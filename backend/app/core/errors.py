"""Errors the API turns into a message for the student."""


class MissingData(LookupError):
    """Expected content is not in the database (for example the catalogue was never imported).

    Only this error is reported as "missing data". A plain KeyError or IndexError is a programming
    mistake and is logged and reported as an internal error instead.
    """
