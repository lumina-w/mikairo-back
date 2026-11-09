"""Audit events and the `email_verified` mirror (SR-13)."""

from typing import Any

from allauth.account.models import EmailAddress
from allauth.account.signals import (
    email_confirmed,
    password_changed,
    password_reset,
    user_logged_in,
    user_signed_up,
)
from django.contrib.auth.signals import user_logged_out
from django.dispatch import receiver

from core.audit import record
from core.models import AuditAction


def _sync_email_verified(user: Any) -> None:
    verified = EmailAddress.objects.filter(
        user=user, email__iexact=user.email, verified=True
    ).exists()
    if user.email_verified != verified:
        user.email_verified = verified
        user.save(update_fields=["email_verified", "updated_at"])


@receiver(user_logged_in)
def on_login(sender: Any, request: Any, user: Any, **kwargs: Any) -> None:
    _sync_email_verified(user)
    record(AuditAction.LOGIN, user=user, request=request)


@receiver(user_logged_out)
def on_logout(sender: Any, request: Any, user: Any, **kwargs: Any) -> None:
    if user is not None:
        record(AuditAction.LOGOUT, user=user, request=request)


@receiver(user_signed_up)
def on_signed_up(sender: Any, request: Any, user: Any, **kwargs: Any) -> None:
    _sync_email_verified(user)


@receiver(email_confirmed)
def on_email_confirmed(sender: Any, request: Any, email_address: Any, **kwargs: Any) -> None:
    _sync_email_verified(email_address.user)


@receiver(password_changed)
def on_password_changed(sender: Any, request: Any, user: Any, **kwargs: Any) -> None:
    record(AuditAction.PASSWORD_CHANGE, user=user, request=request)


@receiver(password_reset)
def on_password_reset(sender: Any, request: Any, user: Any, **kwargs: Any) -> None:
    record(AuditAction.PASSWORD_RESET, user=user, request=request)
