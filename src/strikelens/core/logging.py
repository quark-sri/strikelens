"""Key-value JSON logs to ``logs/`` (constitution VI). Each line of a run carries its run_id."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import TextIO

import structlog


def configure_logging(log_dir: Path | None = Path("logs"), level: int = logging.INFO) -> None:
    """Write JSON log lines to ``log_dir/strikelens.log``. With no folder, write to stderr."""
    stream: TextIO
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        stream = (log_dir / "strikelens.log").open("a", encoding="utf-8")
    else:
        stream = sys.stderr
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(sort_keys=True),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.WriteLoggerFactory(file=stream),
        cache_logger_on_first_use=False,
    )


def bind_run(run_id: str) -> None:
    """Add ``run_id`` to each log line until ``unbind_run``."""
    structlog.contextvars.bind_contextvars(run_id=run_id)


def unbind_run() -> None:
    structlog.contextvars.unbind_contextvars("run_id")


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger
