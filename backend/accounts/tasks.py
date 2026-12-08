from celery import shared_task

from accounts.services.deletion import purge_due_accounts
from accounts.services.export import build_export


@shared_task
def build_data_export(export_id: str) -> str:
    return build_export(export_id).status


@shared_task
def purge_deleted_accounts() -> int:
    return purge_due_accounts()
