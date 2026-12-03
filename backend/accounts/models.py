import uuid
from typing import Any, ClassVar

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models, transaction
from django.db.models.functions import Lower

from core.models import BaseModel


class Locale(models.TextChoices):
    ES = "es", "es"
    EN = "en", "en"


class Theme(models.TextChoices):
    LIGHT = "light", "light"
    DARK = "dark", "dark"
    SYSTEM = "system", "system"


class UserManager(BaseUserManager["User"]):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email: str | None) -> str:
        return (email or "").strip().lower()

    def _create(self, email: str, password: str | None, **extra: Any) -> "User":
        if not email:
            raise ValueError("Email is required.")
        user = self.model(email=self.normalize_email(email), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra: Any) -> "User":
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email: str, password: str | None = None, **extra: Any) -> "User":
        extra["is_staff"] = True
        extra["is_superuser"] = True
        return self._create(email, password, **extra)

    def get_by_natural_key(self, username: str | None) -> "User":
        return self.get(email__iexact=self.normalize_email(username))


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user from the first migration (docs/data-model/erd.md)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    display_name = models.CharField(max_length=80, blank=True)
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.ES)
    timezone = models.CharField(max_length=64, default="UTC")
    week_start_day = models.PositiveSmallIntegerField(default=0)
    theme = models.CharField(max_length=6, choices=Theme.choices, default=Theme.SYSTEM)
    email_verified = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    coin_balance = models.PositiveIntegerField(default=0)
    privacy_policy_version = models.CharField(max_length=16, blank=True)
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)
    sensitive_data_consent_at = models.DateTimeField(null=True, blank=True)
    last_period_evaluation_at = models.DateTimeField(null=True, blank=True)
    onboarding_completed_at = models.DateTimeField(null=True, blank=True)
    notify_focus_phase_end = models.BooleanField(default=True)
    notify_weekly_report = models.BooleanField(default=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    purge_after = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="uniq_user_email_ci"),
            models.CheckConstraint(
                condition=models.Q(week_start_day__gte=0, week_start_day__lte=6),
                name="user_week_start_day_range",
            ),
        ]
        # The internal commercial API pages accounts by (updated_at, id)
        # (LW-STD-IPI IPI-API-08); without it every page sorts the whole table.
        indexes = [
            models.Index(fields=["updated_at", "id"], name="user_updated_at_id_idx"),
        ]

    def __str__(self) -> str:
        return self.email

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.email = (self.email or "").strip().lower()
        # Signal receivers (the commercial outbox) write in the same transaction.
        with transaction.atomic():
            super().save(*args, **kwargs)


class ExportStatus(models.TextChoices):
    PENDING = "pending", "pending"
    READY = "ready", "ready"
    FAILED = "failed", "failed"
    EXPIRED = "expired", "expired"


class DataExport(BaseModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="exports")
    status = models.CharField(
        max_length=8, choices=ExportStatus.choices, default=ExportStatus.PENDING
    )
    file_path = models.CharField(max_length=500, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
