"""Structured JSON logs with a scrubbing filter (SR-12)."""

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

SENSITIVE_KEYS = re.compile(
    r"(pass(word)?|token|secret|cookie|session|authorization|csrf|email|title|note|key)", re.I
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_RESERVED = set(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}


def _scrub(value: Any) -> Any:
    if isinstance(value, str):
        return EMAIL.sub("[email]", value)
    if isinstance(value, dict):
        return {
            k: ("[redacted]" if SENSITIVE_KEYS.search(str(k)) else _scrub(v))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return value


class ScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = EMAIL.sub("[email]", record.msg)
        if record.args:
            record.args = (
                tuple(_scrub(a) for a in record.args)
                if isinstance(record.args, tuple)
                else record.args
            )
        for key in list(vars(record)):
            if key not in _RESERVED:
                value = getattr(record, key)
                setattr(record, key, "[redacted]" if SENSITIVE_KEYS.search(key) else _scrub(value))
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)
