"""JSON loglama ve Prometheus metrikleri."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

EXTRA_KEYS = ("request_id", "method", "path", "status", "duration_ms", "event", "target")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload |= {k: getattr(record, k) for k in EXTRA_KEYS if hasattr(record, k)}
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("perde")
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False


class Metrics:
    """Her uygulama örneğinin kendi kaydı vardır; testler birbirini etkilemez."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "perde_http_requests_total",
            "HTTP istek sayısı",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.latency = Histogram(
            "perde_http_request_seconds", "İstek süresi", ["route"], registry=self.registry
        )
        self.submissions = Counter(
            "perde_submissions_total", "Film başvuruları", ["result"], registry=self.registry
        )
        self.scores = Counter("perde_scores_total", "Verilen jüri puanı", registry=self.registry)
        self.films = Gauge(
            "perde_films", "Duruma göre film sayısı", ["status"], registry=self.registry
        )
