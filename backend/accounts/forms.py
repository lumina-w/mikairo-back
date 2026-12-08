"""Extra signup fields for django-allauth headless (ACCOUNT_SIGNUP_FORM_CLASS).

The headless SignupInput inherits from this form, so these fields are part
of `POST /api/v1/auth/browser/v1/auth/signup` and of the provider signup.
"""

from typing import Any

from django import forms
from django.conf import settings
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from accounts.models import Locale
from accounts.services.profile import apply_signup_profile
from accounts.validators import validate_timezone


class SignupForm(forms.Form):
    display_name = forms.CharField(max_length=80, required=False)
    locale = forms.ChoiceField(choices=Locale.choices, required=False)
    timezone = forms.CharField(max_length=64, required=False, validators=[validate_timezone])
    privacy_policy_version = forms.CharField(max_length=16)
    accept_privacy_policy = forms.BooleanField(required=True)
    sensitive_data_consent = forms.BooleanField(required=False)

    def clean_privacy_policy_version(self) -> str:
        version: str = self.cleaned_data["privacy_policy_version"]
        if version != settings.PRIVACY_POLICY_VERSION:
            raise forms.ValidationError(
                _("Accept the current privacy policy."), code="outdated_privacy_policy"
            )
        return version

    def signup(self, request: HttpRequest, user: Any) -> None:
        apply_signup_profile(user, self.cleaned_data, request=request)
