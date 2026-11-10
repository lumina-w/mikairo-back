from django.db import migrations, models

# Codes removed on 10-11-2026 and their replacement: the same mapping the PWA
# showed before, so nothing changes on screen (core.enums.REMOVED_CATEGORY_COLORS).
REMAP = {"red": "rose", "yellow": "indigo", "pink": "fuchsia"}


def remap_colors(apps, schema_editor):
    """Move stored rows to the new codes; each changed row takes a new
    change_seq under the writer lock, so an incremental pull sends it (ADR 0013)."""
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [727_001])
        for old, new in REMAP.items():
            cursor.execute(
                "UPDATE categories_category SET color = %s, "
                "change_seq = nextval('kairo_change_seq'), updated_at = now() "
                "WHERE color = %s",
                [new, old],
            )


class Migration(migrations.Migration):

    dependencies = [
        ("categories", "0001_create_category"),
        ("core", "0002_create_change_seq_sequence"),
    ]

    operations = [
        migrations.AlterField(
            model_name="category",
            name="color",
            field=models.CharField(
                choices=[
                    ("blue", "blue"),
                    ("indigo", "indigo"),
                    ("violet", "violet"),
                    ("fuchsia", "fuchsia"),
                    ("rose", "rose"),
                    ("orange", "orange"),
                    ("amber", "amber"),
                    ("lime", "lime"),
                    ("green", "green"),
                    ("teal", "teal"),
                    ("cyan", "cyan"),
                    ("slate", "slate"),
                ],
                max_length=10,
            ),
        ),
        migrations.RunPython(remap_colors, migrations.RunPython.noop),
    ]
