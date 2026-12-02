"""Go-live: one synthetic `account.created` per existing account (IPI-DATA-06).

Accounts already purged left nothing to describe, so history starts here.
"""

from django.db import migrations
from django.utils import timezone

OUTBOX_LOCK_KEY = 727_002


def _iso(value):
    return value.isoformat().replace("+00:00", "Z") if value else None


def emit_synthetic_events(apps, schema_editor):
    user_model = apps.get_model("accounts", "User")
    event_model = apps.get_model("commercial", "CommercialEvent")
    connection = schema_editor.connection
    now = timezone.now()
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [OUTBOX_LOCK_KEY])
        for user in user_model.objects.order_by("created_at").iterator():
            if user.deleted_at is not None:
                status = "deleted"
            else:
                status = "active" if user.is_active else "suspended"
            cursor.execute("SELECT nextval('commercial_event_seq')")
            event_model.objects.create(
                sequence=int(cursor.fetchone()[0]),
                type="account.created",
                account_id=user.pk,
                occurred_at=now,
                data={
                    "id": str(user.pk),
                    "account_type": "individual",
                    "status": status,
                    "created_at": _iso(user.created_at),
                    "updated_at": _iso(user.updated_at),
                    "deleted_at": _iso(user.deleted_at),
                    "erased": False,
                    "country": None,
                    "members_count": 1,
                    "current_plan_code": "free",
                    "current_subscription_status": "free",
                    "acquisition": None,
                    "contact": None,
                    "display_name": None,
                    "synthetic": True,
                },
            )


class Migration(migrations.Migration):

    dependencies = [
        ("commercial", "0001_commercial_tables"),
        ("accounts", "0002_add_onboarding_and_alert_preferences"),
    ]

    operations = [
        migrations.RunPython(emit_synthetic_events, migrations.RunPython.noop),
    ]
