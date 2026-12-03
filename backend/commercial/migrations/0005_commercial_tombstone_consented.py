from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("commercial", "0004_internal_access_log_request_id"),
    ]

    operations = [
        migrations.AddField(
            model_name="commercialtombstone",
            name="consented",
            field=models.BooleanField(default=False),
        ),
    ]
