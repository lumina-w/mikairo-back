"""Product emails outside allauth, rendered in the user's locale."""

from typing import Any

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import translation


def send_user_email(
    user: Any, template: str, context: dict[str, Any] | None = None, *, to: str | None = None
) -> None:
    ctx = {
        "app_name": settings.APP_NAME,
        "app_url": settings.APP_URL,
        "user": user,
        **(context or {}),
    }
    with translation.override(user.locale or settings.LANGUAGE_CODE):
        subject = render_to_string(f"accounts/email/{template}_subject.txt", ctx).strip()
        body = render_to_string(f"accounts/email/{template}_message.txt", ctx)
    message = EmailMultiAlternatives(
        subject=f"[{settings.APP_NAME}] {subject}",
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to or user.email],
    )
    message.send()
