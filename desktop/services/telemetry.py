"""Service helper types."""
from __future__ import annotations


class ServiceError(Exception):
    """A user-facing failure with a stable error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def unavailable(value):
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None
