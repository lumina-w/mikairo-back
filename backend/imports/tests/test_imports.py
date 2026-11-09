import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from categories.models import Category
from core.models import AuditLog
from habits.models import Habit
from imports.models import ImportJob
from imports.services.jobs import HEADER, purge_expired_jobs

pytestmark = pytest.mark.django_db
UPLOAD = "/api/v1/imports/habits"
HEAD = ",".join(HEADER)
GOOD = (
    f"{HEAD}\n"
    "Read,,positive,Mind,minutes,20,30,daily,,,1,21:00\n"
    "No sugar,,negative,Health,,,,daily,1;2;3;4;5,,,\n"
)
BAD = GOOD + "Walk,,positive,Health,minutes,60,30,daily,,,1,\n"


def send(client, text, key="imp-00000001", name="habits.csv", ctype="text/csv", raw=None):
    upload = SimpleUploadedFile(name, raw if raw is not None else text.encode(), content_type=ctype)
    return client.post(UPLOAD, {"file": upload}, format="multipart", HTTP_IDEMPOTENCY_KEY=key)


def test_template(auth_client):
    response = auth_client.get("/api/v1/imports/habits/template")
    assert response.status_code == 200 and response["Content-Type"].startswith("text/csv")
    assert response.content.decode().splitlines()[0] == HEAD


def test_upload_validates_and_creates_nothing(auth_client, user):
    response = send(auth_client, "﻿" + BAD)
    assert response.status_code == 201, response.json()
    job = response.json()
    assert job["status"] == "validated" and (job["total_rows"], job["valid_rows"]) == (3, 2)
    assert job["errors"] == [
        {
            "row": 3,
            "field": "target",
            "code": "target_below_minimum",
            "message": "Must be greater than or equal to the minimum.",
        }
    ]
    assert [p["valid"] for p in job["preview"]] == [True, True, False]
    assert job["preview"][1]["unit"] == "check"
    assert not Habit.objects.filter(user=user).exists()


def test_confirm_modes(auth_client, user):
    job = send(auth_client, BAD).json()
    url = f"/api/v1/imports/{job['id']}/confirm"
    refused = auth_client.post(
        url, {"mode": "all"}, format="json", HTTP_IDEMPOTENCY_KEY="conf-0001"
    )
    assert refused.status_code == 422 and refused.json()["code"] == "import_has_errors"
    done = auth_client.post(
        url, {"mode": "valid_only"}, format="json", HTTP_IDEMPOTENCY_KEY="conf-0002"
    )
    assert done.status_code == 200 and done.json()["status"] == "confirmed"
    habits = Habit.objects.filter(user=user)
    assert habits.count() == 2 and len(done.json()["created_ids"]) == 2
    read = habits.get(title="Read")
    assert read.category.name == "Mind" and read.reminders.get().local_time.hour == 21
    assert Category.objects.filter(user=user).count() == 2
    again = auth_client.post(
        url, {"mode": "valid_only"}, format="json", HTTP_IDEMPOTENCY_KEY="conf-0003"
    )
    assert again.status_code == 409 and again.json()["code"] == "import_already_confirmed"
    assert AuditLog.objects.filter(action="import_confirm").count() == 1


def test_existing_category_is_reused_case_insensitively(auth_client, user):
    Category.objects.create(user=user, name="mind", color="blue")
    job = send(auth_client, GOOD).json()
    auth_client.post(
        f"/api/v1/imports/{job['id']}/confirm",
        {"mode": "all"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="conf-0004",
    )
    assert Category.objects.filter(user=user, name__iexact="mind").count() == 1


@pytest.mark.parametrize(
    ("text", "kwargs", "status", "code"),
    [
        ("title,kind\nRead,positive\n", {}, 422, "import_invalid_header"),
        (
            "",
            {"raw": (HEAD + "\nCaf\xe9,,negative,,,,,daily,,,,\n").encode("latin-1")},
            422,
            "import_invalid_encoding",
        ),
        (GOOD, {"ctype": "image/png"}, 415, "unsupported_media_type"),
    ],
)
def test_upload_refusals(auth_client, text, kwargs, status, code):
    response = send(auth_client, text, **kwargs)
    assert response.status_code == status and response.json()["code"] == code


@override_settings(IMPORT_MAX_ROWS=2, IMPORT_MAX_BYTES=400)
def test_limits(auth_client):
    assert send(auth_client, BAD).json()["code"] == "import_too_many_rows"
    big = HEAD + "\n" + "x" * 500
    assert send(auth_client, big, key="imp-00000002").status_code == 413


def test_messages_follow_the_locale(auth_client, user):
    user.locale = "es"
    user.save()
    error = send(auth_client, BAD).json()["errors"][0]
    assert error["message"] == "Debe ser mayor o igual al mínimo."


def test_expiry_and_scope(auth_client, other_user, user):
    from datetime import timedelta

    from django.utils import timezone

    job = send(auth_client, GOOD).json()
    ImportJob.objects.filter(id=job["id"]).update(expires_at=timezone.now() - timedelta(minutes=1))
    gone = auth_client.post(
        f"/api/v1/imports/{job['id']}/confirm",
        {"mode": "all"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="conf-0005",
    )
    assert gone.status_code == 410 and gone.json()["code"] == "import_expired"
    assert purge_expired_jobs() == 1 and ImportJob.objects.get(id=job["id"]).rows is None
    theirs = ImportJob.objects.create(
        user=other_user, file_sha256="0" * 64, expires_at=timezone.now() + timedelta(hours=1)
    )
    assert auth_client.get(f"/api/v1/imports/{theirs.id}").status_code == 404
    assert auth_client.get(f"/api/v1/imports/{job['id']}").json()["status"] == "validated"
