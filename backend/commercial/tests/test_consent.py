"""Only accounts that accepted the policy naming the purpose leave Mikairo."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.services.deletion import purge_due_accounts
from accounts.tests.factories import UserFactory
from commercial.models import CommercialTombstone
from commercial.selectors.consent import consenting_versions
from commercial.services.activity import reporting_today, snapshot_day

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def consent_covers_factory_users(settings):
    """Policy 2 names the purpose and is current; the factory default (1) does not."""
    settings.PRIVACY_POLICY_VERSION = "2"
    settings.INTERNAL_COMMERCIAL_CONSENT_POLICY_VERSION = 2


def problem_code(response):
    return response.json()["code"]


def purge(user):
    user.purge_after = timezone.now() - timedelta(seconds=1)
    user.deleted_at = timezone.now()
    user.is_active = False
    user.save()
    purge_due_accounts()


def test_versions_run_from_the_first_consenting_one_to_the_current(settings):
    assert consenting_versions() == ["2"]
    settings.PRIVACY_POLICY_VERSION = "4"
    assert consenting_versions() == ["2", "3", "4"]
    settings.PRIVACY_POLICY_VERSION = "1"
    assert consenting_versions() == []
    settings.PRIVACY_POLICY_VERSION = "draft"
    assert consenting_versions() == []


def test_accounts_list_only_consenting_users(service):
    UserFactory(privacy_policy_version="1")
    consenting = UserFactory(privacy_policy_version="2")
    ids = [row["id"] for row in service("/accounts").json()["data"]]
    assert ids == [str(consenting.pk)]


def test_detail_of_a_non_consenting_account_is_not_found(service):
    other = UserFactory(privacy_policy_version="1")
    assert problem_code(service(f"/accounts/{other.pk}")) == "not_found"


def test_events_of_non_consenting_accounts_are_withheld(service):
    UserFactory(privacy_policy_version="1")
    consenting = UserFactory(privacy_policy_version="2")
    rows = service("/events").json()["data"]
    assert {row["account_id"] for row in rows} == {str(consenting.pk)}


def test_consent_given_later_releases_the_account_and_its_events(service):
    user = UserFactory(privacy_policy_version="1")
    assert service("/accounts").json()["data"] == []
    user.privacy_policy_version = "2"
    user.save()
    assert [row["id"] for row in service("/accounts").json()["data"]] == [str(user.pk)]
    assert {row["account_id"] for row in service("/events").json()["data"]} == {str(user.pk)}


def test_tombstones_record_consent_and_only_consented_ones_are_served(service):
    shared = UserFactory(privacy_policy_version="2")
    withheld = UserFactory(privacy_policy_version="1")
    purge(shared)
    purge(withheld)
    assert CommercialTombstone.objects.get(account_id=shared.pk).consented is True
    assert CommercialTombstone.objects.get(account_id=withheld.pk).consented is False
    assert service(f"/accounts/{shared.pk}").json()["erased"] is True
    assert problem_code(service(f"/accounts/{withheld.pk}")) == "not_found"
    accounts = {row["account_id"] for row in service("/events").json()["data"]}
    assert accounts == {str(shared.pk)}


def test_activity_counts_include_every_user(service):
    UserFactory(privacy_policy_version="1")
    UserFactory(privacy_policy_version="2")
    row = snapshot_day(reporting_today())
    assert row.registered_users == 2
