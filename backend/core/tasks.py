import logging

from celery import shared_task

from core import registry
from core.idempotency import purge_expired_records

logger = logging.getLogger(__name__)


@shared_task
def cleanup_expired() -> int:
    """Daily cleanup: idempotency records plus every registered cleaner."""
    total = purge_expired_records()
    for cleaner in registry.cleaners():
        try:
            total += cleaner()
        except Exception:
            logger.exception("cleanup_failed", extra={"cleaner": cleaner.__name__})
    logger.info("cleanup_expired_done", extra={"deleted": total})
    return total
