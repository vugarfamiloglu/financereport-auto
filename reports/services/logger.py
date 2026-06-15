"""Tiny persistent logger that writes to the AppLog table for the in-app monitor."""

from __future__ import annotations

from reports.models import AppLog


def log_event(level: str, source: str, message: str) -> None:
    try:
        AppLog.objects.create(level=level, source=source, message=message[:400])
    except Exception:
        # Logging must never break a request.
        pass


def debug(source: str, message: str) -> None:
    log_event(AppLog.Level.DEBUG, source, message)


def info(source: str, message: str) -> None:
    log_event(AppLog.Level.INFO, source, message)


def warn(source: str, message: str) -> None:
    log_event(AppLog.Level.WARN, source, message)


def error(source: str, message: str) -> None:
    log_event(AppLog.Level.ERROR, source, message)
