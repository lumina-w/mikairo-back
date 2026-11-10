from django.db import migrations, models
from django.db.models import F


def mark_existing_users_onboarded(apps, schema_editor):
    """Accounts created before the field existed already went through signup."""
    User = apps.get_model("accounts", "User")
    User.objects.filter(onboarding_completed_at__isnull=True).update(
        onboarding_completed_at=F("created_at")
    )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_create_user_and_data_export"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="notify_focus_phase_end",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="user",
            name="notify_weekly_report",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="user",
            name="onboarding_completed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(mark_existing_users_onboarded, migrations.RunPython.noop),
    ]
