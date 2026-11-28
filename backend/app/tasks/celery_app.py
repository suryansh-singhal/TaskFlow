from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

s = get_settings()

celery_app = Celery(
    "taskflow",
    broker=s.celery_broker_url,
    backend=s.celery_result_backend,
    include=["app.tasks.jobs"],
)
celery_app.conf.update(
    task_always_eager=s.celery_task_always_eager,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "deadline-reminders-hourly": {
            "task": "taskflow.send_deadline_reminders",
            "schedule": crontab(minute=0),
        },
        "purge-expired-tokens-daily": {
            "task": "taskflow.purge_expired_tokens",
            "schedule": crontab(hour=3, minute=0),
        },
    },
)
