"""Celery application and Beat schedule configuration."""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

celery_app = Celery(
    "inventory_reservation_engine",
    broker=settings.celery_broker_url,
    include=["app.workers.expiry_tasks"],
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "release-expired-reservations-periodic": {
            "task": "release_expired_reservations",
            "schedule": float(settings.expiry_scan_interval_seconds),
        }
    },
)
