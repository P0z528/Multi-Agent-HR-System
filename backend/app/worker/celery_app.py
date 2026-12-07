"""Worker Celery. Kolejka cv przerabia wgrane CV pojedynczo, żeby nie zalać lokalnego modelu."""

import os

from celery import Celery

celery_app = Celery(
    "hr_assistant",
    broker=os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0"),
    backend=os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/1"),
)
celery_app.conf.update(
    task_default_queue="cv",
    include=["app.worker.tasks"],
    worker_prefetch_multiplier=1,
    task_acks_late=True,
)
