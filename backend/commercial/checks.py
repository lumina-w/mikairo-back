from typing import Any

from django.core import checks

from .services.profile import profile_errors


@checks.register(checks.Tags.compatibility)
def check_product_profile(app_configs: Any = None, **kwargs: Any) -> list[checks.CheckMessage]:
    """Fail `manage.py check` (CI and deploy) on a malformed `PRODUCT_PROFILE_*` value."""
    return [
        checks.Error(message, hint="See docs/environment.md.", id="commercial.E001")
        for message in profile_errors()
    ]
