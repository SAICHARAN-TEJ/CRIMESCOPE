"""Markedline — Celery configuration (Redis broker and results)."""

from __future__ import annotations

import logging

from celery import Celery

from app.core.config import get_settings

# Celery logs what every task returns. Here that is the text of the evidence.
logging.getLogger("celery.app.trace").setLevel(logging.WARNING)

_settings = get_settings()

app = Celery(
    "crimescope",
    broker=_settings.redis_url,
    backend=_settings.redis_url,
    include=["app.engine.tasks"],
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    # A task is confirmed only when finished, so a crashed worker's case is picked
    # up again. The broker must wait longer than the longest task before doing so.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    broker_transport_options={"visibility_timeout": 7200, "socket_timeout": 10},
    worker_prefetch_multiplier=1,
    # Media libraries leak: replace worker processes regularly.
    worker_max_tasks_per_child=50,
    worker_max_memory_per_child=1_500_000,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
    task_default_queue="pipeline",
    task_routes={"app.engine.tasks.process_evidence": {"queue": "media"}},
)
