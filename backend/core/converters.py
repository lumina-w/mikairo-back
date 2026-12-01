"""URL converters shared by the apps."""

from datetime import date


class IsoDateConverter:
    """`YYYY-MM-DD` path segment as a `date`; an impossible date does not match (404)."""

    regex = r"\d{4}-\d{2}-\d{2}"

    def to_python(self, value: str) -> date:
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(value) from exc

    def to_url(self, value: date | str) -> str:
        return value.isoformat() if isinstance(value, date) else value
