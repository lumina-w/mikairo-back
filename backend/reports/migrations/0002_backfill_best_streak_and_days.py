"""Backfill `best_streak`, `days_due` and `days_met` into stored weekly reports (R11).

Reports generated before 10-11-2026 lack the fields; this computes them from
the stored period results with the rules of `reports.services.weekly`, so
every payload matches the contract. Lines and summaries that already carry a
field keep it.
"""

from datetime import timedelta

from django.db import migrations
from django.db.models import Max


def backfill(apps, schema_editor):
    WeeklyReport = apps.get_model("reports", "WeeklyReport")
    PeriodResult = apps.get_model("tracking", "PeriodResult")
    for report in WeeklyReport.objects.all().iterator():
        payload = report.payload or {}
        summary = payload.setdefault("summary", {})
        lines = payload.setdefault("habits", [])
        week_end = report.week_start + timedelta(days=6)
        habit_ids = [line["habit"] for line in lines]
        best = {
            str(row["habit_id"]): int(row["best"] or 0)
            for row in PeriodResult.objects.filter(
                habit_id__in=habit_ids, period_start__lte=week_end
            )
            .values("habit_id")
            .annotate(best=Max("streak_after"))
        }
        daily = PeriodResult.objects.filter(
            habit_id__in=habit_ids,
            period_end__gte=report.week_start,
            period_end__lte=week_end,
            config_version__frequency="daily",
        )
        for line in lines:
            line.setdefault("best_streak", best.get(str(line["habit"]), 0))
        summary.setdefault(
            "best_streak", max((line["best_streak"] for line in lines), default=0)
        )
        summary.setdefault("days_due", daily.count())
        summary.setdefault("days_met", daily.filter(met_minimum=True).count())
        report.payload = payload
        report.save(update_fields=["payload"])


class Migration(migrations.Migration):
    dependencies = [
        ("reports", "0001_create_weekly_report"),
        ("tracking", "0001_create_log_period_result_and_milestone"),
    ]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
