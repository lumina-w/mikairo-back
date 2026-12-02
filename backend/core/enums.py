"""Product-wide enumerations returned as stable codes (GET /meta/enums).

The values are the contract's (docs/api/openapi.yaml in mikairo-docs); the
frontend translates labels, so the labels here are only for the Django
admin.
"""

from django.db import models


class HabitKind(models.TextChoices):
    POSITIVE = "positive", "positive"
    NEGATIVE = "negative", "negative"


class LinkType(models.TextChoices):
    FREE = "free", "free"
    CALENDAR = "calendar", "calendar"


class Unit(models.TextChoices):
    CHECK = "check", "check"
    TIMES = "times", "times"
    MINUTES = "minutes", "minutes"
    HOURS = "hours", "hours"
    LITERS = "liters", "liters"
    MILLILITERS = "milliliters", "milliliters"
    GRAMS = "grams", "grams"


class Frequency(models.TextChoices):
    DAILY = "daily", "daily"
    WEEKLY = "weekly", "weekly"
    MONTHLY = "monthly", "monthly"


class CategoryColor(models.TextChoices):
    """The 12 category swatches of the visual design, in its order."""

    BLUE = "blue", "blue"
    INDIGO = "indigo", "indigo"
    VIOLET = "violet", "violet"
    FUCHSIA = "fuchsia", "fuchsia"
    ROSE = "rose", "rose"
    ORANGE = "orange", "orange"
    AMBER = "amber", "amber"
    LIME = "lime", "lime"
    GREEN = "green", "green"
    TEAL = "teal", "teal"
    CYAN = "cyan", "cyan"
    SLATE = "slate", "slate"


# Codes removed on 10-11-2026 and the code that replaced each one.
REMOVED_CATEGORY_COLORS = {"red": "rose", "yellow": "indigo", "pink": "fuchsia"}


class NotificationType(models.TextChoices):
    MILESTONE = "milestone", "milestone"
    HABIT_CONSOLIDATED = "habit_consolidated", "habit_consolidated"
    WEEKLY_REPORT = "weekly_report", "weekly_report"
    CALENDAR_SYNC_ERROR = "calendar_sync_error", "calendar_sync_error"
    CALENDAR_LINK_BROKEN = "calendar_link_broken", "calendar_link_broken"


MILESTONE_THRESHOLDS = (7, 14, 30, 90, 180, 365)

LIMITS = {
    "habit_title_max": 60,
    "habit_description_max": 500,
    "category_name_max": 40,
    "note_max": 280,
    "checkins_per_day_max": 10,
    "reminders_per_habit_max": 10,
    "import_max_bytes": 1024 * 1024,
    "import_max_rows": 500,
    "sync_max_operations": 500,
    "checkin_label_max": 24,
    "quick_adds_max": 4,
}
