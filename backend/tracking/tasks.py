import logging

from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone

from core.time import local_date_of, local_today
from tracking.services.evaluation import evaluate_user

logger = logging.getLogger(__name__)


@shared_task
def enqueue_period_evaluations() -> int:
    """Hourly: users whose local midnight passed since their last evaluation (R1, R2)."""
    now = timezone.now()
    count = 0
    users = get_user_model().objects.filter(is_active=True, deleted_at__isnull=True)
    for user in users.only("id", "timezone", "last_period_evaluation_at"):
        last = user.last_period_evaluation_at
        if last is None or local_date_of(user, last) < local_today(user, now):
            evaluate_user_periods.delay(str(user.id))
            count += 1
    logger.info("period_evaluations_enqueued", extra={"count": count})
    return count


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=5)
def evaluate_user_periods(user_id: str) -> int:
    user = get_user_model().objects.filter(id=user_id, is_active=True).first()
    if user is None:
        return 0
    return evaluate_user(user)


@shared_task
def purge_tombstones() -> int:
    """Daily at 04:00 UTC: tombstones and soft deletes past `TOMBSTONE_RETENTION_DAYS`."""
    from tracking.services.sync import purge_tombstones as purge

    return purge()
