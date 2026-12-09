from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

from commercial.models import ActivityDaily, CommercialEvent, CommercialEventType
from commercial.selectors.consent import consenting_users
from commercial.services.activity import reporting_today
from tracking.models import HabitLog

pytestmark = pytest.mark.django_db


@pytest.fixture
def local(settings):
    settings.DEBUG = True
    settings.PRIVACY_POLICY_VERSION = "2"
    settings.INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION = 2
    return settings


def demo_users():
    return get_user_model().objects.filter(email__endswith="@demo.example.com")


def test_creates_consenting_accounts_with_past_sign_ups_and_activity(local):
    call_command("seed_commercial_demo", accounts=30, days=14)

    users = demo_users()
    assert users.count() == 30
    assert set(consenting_users().filter(pk__in=users)) == set(users)
    today = reporting_today()
    created = CommercialEvent.objects.filter(type=CommercialEventType.ACCOUNT_CREATED)
    assert created.count() == 30
    assert all(event.occurred_at.date() < today for event in created)
    logs = HabitLog.objects.filter(user__in=users)
    assert logs.exists()
    assert all(log.created_at == log.updated_at for log in logs)
    assert ActivityDaily.objects.count() == 14
    assert ActivityDaily.objects.get(date=today - timedelta(days=1)).registered_users > 0


def test_rerun_adds_nothing_and_keeps_the_same_accounts(local):
    call_command("seed_commercial_demo", accounts=10, days=3)
    first = set(demo_users().values_list("email", "display_name"))

    call_command("seed_commercial_demo", accounts=10, days=3)

    assert set(demo_users().values_list("email", "display_name")) == first
    assert CommercialEvent.objects.filter(type=CommercialEventType.ACCOUNT_CREATED).count() == 10


def test_refuses_without_debug(local):
    local.DEBUG = False
    with pytest.raises(CommandError, match="DEBUG"):
        call_command("seed_commercial_demo", accounts=1, days=1)
    assert not demo_users().exists()


def test_refuses_when_no_policy_covers_the_purpose(local):
    local.PRIVACY_POLICY_VERSION = "1"
    with pytest.raises(CommandError, match="PRIVACY_POLICY_VERSION"):
        call_command("seed_commercial_demo", accounts=1, days=1)
    assert not demo_users().exists()
