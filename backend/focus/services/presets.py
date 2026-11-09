from typing import Any

from django.utils.translation import gettext_lazy as _

from core.errors import ApiError

from ..models import FocusPreset


def editable(preset: FocusPreset) -> FocusPreset:
    if preset.is_default:
        raise ApiError(403, "preset_not_editable", _("Default presets cannot be changed."))
    return preset


def create_preset(user: Any, data: dict[str, Any]) -> FocusPreset:
    return FocusPreset.objects.create(user=user, **data)


def update_preset(preset: FocusPreset, data: dict[str, Any]) -> FocusPreset:
    editable(preset)
    for key, value in data.items():
        setattr(preset, key, value)
    preset.save()
    return preset


def delete_preset(preset: FocusPreset) -> None:
    editable(preset).delete()
