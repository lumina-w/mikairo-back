import logging
from datetime import date

from celery import shared_task
from django.contrib.auth import get_user_model

logger = logging.getLogger(__name__)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=5)
def generate_weekly_report(user_id: str, week_start: str) -> bool:
    """R11: build or refresh one weekly report (background-jobs.md)."""
    from reports.services.weekly import generate

    user = get_user_model().objects.filter(id=user_id, is_active=True).first()
    if user is None:
        return False
    generate(user, date.fromisoformat(week_start))
    logger.info("weekly_report_generated", extra={"week_start": week_start})
    return True
