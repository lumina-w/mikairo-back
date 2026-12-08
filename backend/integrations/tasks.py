import logging

from celery import shared_task

from integrations.models import CalendarConnection, CalendarStatus
from integrations.providers.google import ProviderError
from integrations.services.oauth import rotate_tokens
from integrations.services.sync import sync_connection

logger = logging.getLogger(__name__)


@shared_task
def enqueue_calendar_syncs() -> int:
    ids = list(
        CalendarConnection.objects.filter(status=CalendarStatus.ACTIVE).values_list("id", flat=True)
    )
    for connection_id in ids:
        sync_calendar_connection.delay(str(connection_id))
    return len(ids)


@shared_task(autoretry_for=(ProviderError,), retry_backoff=True, max_retries=5)
def sync_calendar_connection(connection_id: str) -> bool:
    connection = CalendarConnection.objects.filter(id=connection_id).first()
    if connection is None:
        return False
    return sync_connection(connection)


@shared_task
def rotate_token_encryption() -> int:
    return rotate_tokens()
