from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    # Built concurrently so production keeps accepting signups and profile
    # saves while the index is created.
    atomic = False

    dependencies = [
        ("accounts", "0002_add_onboarding_and_alert_preferences"),
    ]

    operations = [
        AddIndexConcurrently(
            model_name="user",
            index=models.Index(fields=["updated_at", "id"], name="user_updated_at_id_idx"),
        ),
    ]
