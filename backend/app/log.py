"""Structured logs: readable lines in a terminal, one JSON object per line on a server."""

import sys

import structlog


def configure_logging() -> None:
    if sys.stdout.isatty():
        # Plain, because the default prints local variables, which can hold keys or questions.
        output = [
            structlog.dev.ConsoleRenderer(
                exception_formatter=structlog.dev.plain_traceback
            )
        ]
    else:  # hosting dashboards can search and filter JSON fields
        output = [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ]
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            *output,
        ]
    )
