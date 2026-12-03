"""`internal_api_report`: what the access log says about the internal API."""

import json
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from commercial.models import InternalAccessLog
from commercial.selectors.access_report import access_report

pytestmark = pytest.mark.django_db


def _log(**fields):
    values = {"kid": "k1", "scope": "commercial.accounts:read", "path": "/accounts", "status": 200}
    values.update(fields)
    return InternalAccessLog.objects.create(**values)


def _window():
    now = timezone.now()
    return {"since": now - timedelta(hours=1), "until": now + timedelta(seconds=1)}


def test_empty_window_reports_unknown_rates_not_zero():
    report = access_report(**_window(), slow_ms=1000)
    assert report["requests"] == 0
    assert report["error_rate"] is None and report["p95_ms"] is None
    assert report["anomalies"] == []


def test_counts_latency_keys_and_anomalies():
    for latency in range(10, 110, 10):
        _log(latency_ms=latency, record_count=5)
    _log(status=401, kid="")
    _log(status=429)
    _log(status=500, latency_ms=1500, path="/events")
    old = _log()
    InternalAccessLog.objects.filter(pk=old.pk).update(
        created_at=timezone.now() - timedelta(days=2)
    )
    report = access_report(**_window(), slow_ms=1000)
    assert report["requests"] == 13
    assert (report["unauthorized"], report["throttled"], report["server_errors"]) == (1, 1, 1)
    assert report["error_rate"] == round(3 / 13, 4)
    assert report["p50_ms"] == 50 and report["max_ms"] == 1500
    assert {row["kid"]: row["records"] for row in report["by_kid"]}["k1"] == 50
    assert report["slowest"][0]["path"] == "/events"
    assert set(report["anomalies"]) == {
        "1 server errors",
        "1 throttled requests",
        "1 slow requests",
        "1 requests without a valid key",
    }
    serialized = json.dumps(report)
    assert "jti" not in serialized and "request_id" not in serialized


def test_command_prints_json_and_fails_on_anomalies(capsys):
    _log()
    call_command("internal_api_report", hours=1)
    assert json.loads(capsys.readouterr().out)["requests"] == 1
    _log(status=503)
    with pytest.raises(SystemExit) as exit_info:
        call_command("internal_api_report", hours=1)
    assert exit_info.value.code == 1
