import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from accounts.tests.factories import UserFactory
from commercial.models import ActivityDaily, CommercialEvent, CommercialTombstone
from commercial.selectors.activity import activity_counts, day_start
from commercial.services.activity import prune, reporting_today, snapshot_day
from focus.models import FocusSession
from tracking.models import HabitLog
from tracking.tests.helpers import make_habit

pytestmark = pytest.mark.django_db

DAY = date(2026, 11, 20)
BOGOTA = ZoneInfo("America/Bogota")


def at(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=BOGOTA)


def habit_log(user, when: datetime) -> HabitLog:
    habit = make_habit(user, DAY - timedelta(days=60))
    log = HabitLog.objects.create(
        id=uuid.uuid4(),
        user=user,
        habit=habit,
        local_date=when.date(),
        value=1,
        source="manual",
        client_created_at=when,
        updated_at=when,
    )
    HabitLog.objects.filter(pk=log.pk).update(created_at=when, updated_at=when)
    return log


def completed_session(user, ended: datetime) -> None:
    habit = make_habit(user, DAY - timedelta(days=60))
    FocusSession.objects.create(
        user=user,
        habit=habit,
        config={"focus_minutes": 25, "break_minutes": 5},
        started_at=ended - timedelta(minutes=25),
        ended_at=ended,
        status="completed",
        source="timer",
        updated_at=ended,
    )


def feature(counts, key):
    return next(f for f in counts["features"] if f["key"] == key)


def test_day_is_cut_at_the_reporting_timezone():
    assert day_start(DAY) == datetime(2026, 11, 20, 5, tzinfo=ZoneInfo("UTC"))


def test_active_windows_count_logs_and_completed_sessions_but_not_logins():
    today_logger, week_logger, focus_user, idle = (UserFactory() for _ in range(4))
    habit_log(today_logger, at(DAY, 9))
    habit_log(week_logger, at(DAY - timedelta(days=5), 9))
    completed_session(focus_user, at(DAY - timedelta(days=20), 9))
    idle.last_login = at(DAY, 10)
    idle.save(update_fields=["last_login"])
    counts = activity_counts(DAY)
    assert counts["active_users_1d"] == 1
    assert counts["active_users_7d"] == 2
    assert counts["active_users_30d"] == 3
    assert counts["active_accounts_30d"] == 3
    assert feature(counts, "habits") == {"key": "habits", "active_accounts_30d": 2, "events_1d": 1}
    assert feature(counts, "focus")["active_accounts_30d"] == 1


def test_late_evening_log_belongs_to_the_bogota_day():
    user = UserFactory()
    habit_log(user, at(DAY, 23))  # 04:00 UTC of the next day
    assert activity_counts(DAY)["active_users_1d"] == 1
    assert activity_counts(DAY + timedelta(days=1))["active_users_1d"] == 0


def test_registered_and_new_users_and_pending_deletion():
    UserFactory()
    pending = UserFactory()
    pending.deleted_at = day_start(DAY) - timedelta(hours=1)
    pending.is_active = False
    pending.save()
    counts = activity_counts(reporting_today())
    assert counts["registered_users"] == 1
    assert counts["new_users"] == 2


def test_snapshot_is_an_upsert_with_no_user_ids():
    user = UserFactory()
    habit_log(user, at(DAY, 9))
    snapshot_day(DAY)
    row = snapshot_day(DAY)
    assert ActivityDaily.objects.count() == 1
    assert row.active_users_1d == 1
    assert str(user.pk) not in str(row.features)


def test_prune_respects_each_retention():
    user = UserFactory()
    old = reporting_today() - timedelta(days=800)
    ActivityDaily.objects.create(
        date=old,
        registered_users=0,
        new_users=0,
        active_users_1d=0,
        active_users_7d=0,
        active_users_30d=0,
        active_accounts_30d=0,
        computed_at=day_start(old),
    )
    CommercialEvent.objects.filter(account_id=user.pk).update(created_at=day_start(old))
    CommercialTombstone.objects.create(account_id=uuid.uuid4(), erased_at=day_start(old))
    keep = CommercialTombstone.objects.create(
        account_id=uuid.uuid4(), erased_at=day_start(reporting_today())
    )
    assert prune() == {"events": 1, "tombstones": 1, "activity": 1, "access_log": 0}
    assert list(CommercialTombstone.objects.all()) == [keep]


def test_tasks_snapshot_yesterday_and_prune():
    from commercial.tasks import prune_commercial_data, snapshot_daily_activity

    yesterday = reporting_today() - timedelta(days=1)
    assert snapshot_daily_activity() == yesterday.isoformat()
    assert ActivityDaily.objects.filter(date=yesterday).exists()
    assert prune_commercial_data() == {
        "events": 0,
        "tombstones": 0,
        "activity": 0,
        "access_log": 0,
    }
