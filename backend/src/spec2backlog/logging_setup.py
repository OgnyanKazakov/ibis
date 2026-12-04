"""Logging: one line per API request and per event, with a request ID.

Formats: ``text`` (readable lines) or ``json`` (one object per line). Events
carry only IDs, counts, keys, versions, statuses and durations, never content:
no PRD text, prompts, model output, descriptions or secrets.

    log_event(log, "run.item created", run=run_id, local_id="E1", key="EXP-1")
"""

from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from spec2backlog.config import Settings

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

PACKAGE_LOGGER = "spec2backlog"
_HANDLER_NAME = "spec2backlog-handler"
_VALID_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def request_id_from(header: str | None) -> str:
    """Use the caller's X-Request-ID when it is safe to log, else make one."""
    return header if header and _VALID_ID.match(header) else uuid.uuid4().hex[:12]


def log_event(logger: logging.Logger, message: str, level: int = logging.INFO, **fields: Any) -> None:
    logger.log(level, message, extra={"fields": fields})


class _Context(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        if not hasattr(record, "fields"):
            record.fields = {}
        return True


def _time(record: logging.LogRecord) -> str:
    return datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields = " ".join(f"{k}={v}" for k, v in getattr(record, "fields", {}).items())
        line = f"{_time(record)} {record.levelname} {record.name} {record.getMessage()} rid={getattr(record, 'request_id', '-')}"
        if fields:
            line += f" {fields}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "time": _time(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            data["traceback"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str, ensure_ascii=False)


def configure(settings: Settings) -> logging.Logger:
    """Install (or replace) the package's handler. Safe to call more than once."""
    logger = logging.getLogger(PACKAGE_LOGGER)
    for handler in list(logger.handlers):
        if handler.get_name() == _HANDLER_NAME:
            logger.removeHandler(handler)
    handler = logging.StreamHandler(sys.stderr)
    handler.set_name(_HANDLER_NAME)
    handler.addFilter(_Context())
    handler.setFormatter(JsonFormatter() if settings.log_format == "json" else TextFormatter())
    logger.addHandler(handler)
    logger.setLevel(settings.log_level)
    return logger
