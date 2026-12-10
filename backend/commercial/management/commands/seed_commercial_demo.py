"""Fictitious accounts and activity behind the internal commercial API, for local work.

Lúmina OS pulls them through `/internal/commercial/v1` exactly as it pulls production,
so its commercial screens can be built and checked end to end without real data. Every
email is on the reserved `example.com` domain. The command refuses to run unless DEBUG
is on, and running it again only adds the accounts that are missing.
"""

import random
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from commercial.models import CommercialEvent, CommercialEventType
from commercial.selectors.consent import consenting_versions
from commercial.services.activity import reporting_today, snapshot_day
from core.enums import Frequency, HabitKind, Unit
from focus.models import FocusSession, FocusSource, FocusStatus
from habits.models import Habit, HabitConfigVersion
from tracking.models import HabitLog

DOMAIN = "demo.example.com"
HISTORY_DAYS = 180
HABITS = [
    "Tomar agua",
    "Leer 20 minutos",
    "Caminar",
    "Meditar",
    "Dormir temprano",
    "Estudiar ingles",
]
NAMES = ["Ana", "Luis", "Camila", "Andres", "Valentina", "Mateo", "Sofia", "Juan", "Laura", "Diego"]
SURNAMES = ["Gomez", "Rodriguez", "Martinez", "Lopez", "Garcia", "Perez", "Sanchez", "Ramirez"]
INACTIVE_SHARE = 0.05
DELETED_SHARE = 0.04
ENGAGED_SHARE = 0.55
FOCUS_SHARE = 0.35


class Command(BaseCommand):
    help = "Create fictitious consenting accounts with habit and focus activity (local only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--accounts", type=int, default=120)
        parser.add_argument(
            "--days", type=int, default=90, help="Days of daily activity snapshots."
        )
        parser.add_argument(
            "--seed", type=int, default=2027, help="Random seed, for repeatable data."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_commercial_demo only runs with DEBUG on (local development).")
        versions = consenting_versions()
        if not versions:
            raise CommandError(
                "No privacy policy version covers the internal analytics purpose: set "
                "PRIVACY_POLICY_VERSION to at least INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION "
                f"({settings.INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION}) in .env."
            )
        # Repeatable fictitious data, not security.
        rng = random.Random(options["seed"])  # noqa: S311  # nosec B311
        days = options["days"]
        today = reporting_today()
        tz = ZoneInfo(settings.COMMERCIAL_REPORTING_TIMEZONE)

        created = 0
        for index in range(options["accounts"]):
            email = f"cuenta{index + 1:03d}@{DOMAIN}"
            # Draw for every index, created or not, so a rerun keeps the same data.
            plan = _draw(rng, today, days)
            if get_user_model().objects.filter(email=email).exists():
                continue
            _create_account(email, plan, versions[-1], tz)
            created += 1

        for offset in range(days, 0, -1):
            snapshot_day(today - timedelta(days=offset))
        self.stdout.write(
            f"{created} demo accounts created on {DOMAIN}; "
            f"activity snapshots for the last {days} days refreshed."
        )


def _draw(rng: random.Random, today: date, days: int) -> dict[str, Any]:
    signup = today - timedelta(days=rng.randint(1, HISTORY_DAYS))
    roll = rng.random()
    engaged = roll < ENGAGED_SHARE
    first_active = max(signup, today - timedelta(days=days))
    rate = rng.uniform(0.25, 0.85)
    log_days = [
        first_active + timedelta(days=n)
        for n in range((today - first_active).days)
        if engaged and rng.random() < rate
    ]
    focus_days = [d for d in log_days if rng.random() < 0.3] if rng.random() < FOCUS_SHARE else []
    status_roll = rng.random()
    return {
        "name": f"{rng.choice(NAMES)} {rng.choice(SURNAMES)}",
        "signup": signup,
        "signup_hour": rng.randint(7, 22),
        "habit": rng.choice(HABITS),
        "log_days": log_days,
        "focus_days": focus_days,
        "deleted": status_roll < DELETED_SHARE,
        "inactive": DELETED_SHARE <= status_roll < DELETED_SHARE + INACTIVE_SHARE,
    }


def _at(day: date, hour: int, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=tz)


@transaction.atomic
def _create_account(email: str, plan: dict[str, Any], policy: str, tz: ZoneInfo) -> None:
    signed_up = _at(plan["signup"], plan["signup_hour"], tz)
    user_model = get_user_model()
    user = user_model.objects.create_user(
        email=email,
        display_name=plan["name"],
        timezone=str(tz),
        email_verified=True,
        privacy_policy_version=policy,
        privacy_accepted_at=signed_up,
        onboarding_completed_at=signed_up,
    )
    # The sign-up happened in the past: move the row and its outbox event there.
    user_model.objects.filter(pk=user.pk).update(created_at=signed_up)
    CommercialEvent.objects.filter(
        account_id=user.pk, type=CommercialEventType.ACCOUNT_CREATED
    ).update(occurred_at=signed_up)

    if plan["log_days"]:
        _activity(user, plan, tz)

    if plan["deleted"]:
        user.deleted_at = timezone.now()
        user.save()
    elif plan["inactive"]:
        user.is_active = False
        user.save()


def _activity(user: Any, plan: dict[str, Any], tz: ZoneInfo) -> None:
    rule = {
        "unit": Unit.CHECK,
        "minimum": None,
        "target": None,
        "frequency": Frequency.DAILY,
        "schedule_days": None,
        "times_per_period": None,
        "checkins_per_day": 1,
    }
    habit = Habit.objects.create(
        user=user,
        kind=HabitKind.POSITIVE,
        title=plan["habit"],
        start_date=plan["signup"],
        config_effective_from=plan["signup"],
        **rule,
    )
    HabitConfigVersion.objects.create(user=user, habit=habit, effective_from=plan["signup"], **rule)

    logs = [
        HabitLog(
            id=uuid.uuid4(),
            user=user,
            habit=habit,
            local_date=day,
            value=Decimal("1"),
            checkin_index=1,
            source="manual",
            client_created_at=_at(day, 19, tz),
            updated_at=_at(day, 19, tz),
        )
        for day in plan["log_days"]
    ]
    HabitLog.objects.bulk_create(logs)
    # bulk_create stamps created_at with now; activity counts read it, so date it to the log.
    HabitLog.objects.filter(user=user).update(created_at=F("updated_at"))

    FocusSession.objects.bulk_create(
        FocusSession(
            id=uuid.uuid4(),
            user=user,
            habit=habit,
            config={"focus_minutes": 25, "break_minutes": 5, "cycles": 1},
            started_at=_at(day, 7, tz),
            ended_at=_at(day, 7, tz) + timedelta(minutes=25),
            focused_seconds=25 * 60,
            cycles_completed=1,
            status=FocusStatus.COMPLETED,
            source=FocusSource.TIMER,
            updated_at=_at(day, 7, tz) + timedelta(minutes=25),
        )
        for day in plan["focus_days"]
    )
