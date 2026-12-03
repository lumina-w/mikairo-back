"""Idempotent seed command for the initial product catalog (ADR 0016)."""

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.models import (
    BillingInterval,
    CatalogChangeLog,
    CatalogFaq,
    CatalogFeature,
    CatalogPlan,
    CatalogPlanFeature,
    CatalogPlanPrice,
    CurrencyCode,
    FaqCategory,
    FaqSurface,
    FeatureStatus,
    LimitValueType,
    PlanStatus,
    PricingMode,
    ProductAvailability,
    ProductProfile,
)


def _initial_profile_defaults(app_name: str) -> dict[str, Any]:
    return {
        "slug": settings.CATALOG_PRODUCT_SLUG,
        "availability": ProductAvailability.OPEN,
        "waitlist_url": None,
        "docs_url": settings.CATALOG_DOCS_URL,
        "support_email": settings.SUPPORT_EMAIL or "contact@luminaw.co",
        "contact_whatsapp": None,
        "supported_locales": ["es", "en"],
        "tagline": {
            "es": "Hábitos sostenibles con foco real y progreso sin ruido",
            "en": "Sustainable habits with real focus and noise-free progress",
        },
        "summary": {
            "es": (
                f"{app_name} combina seguimiento flexible de hábitos, sesiones de enfoque, "
                "sincronización con Google Calendar y funcionamiento offline en una PWA rápida."
            ),
            "en": (
                f"{app_name} combines flexible habit tracking, focus sessions, "
                "Google Calendar sync and offline-first speed in a single PWA."
            ),
        },
        "value_proposition": {
            "headline": {
                "es": "Construye constancia sin perder tu ritmo",
                "en": "Build consistency without losing your rhythm",
            },
            "subheadline": {
                "es": (
                    "Define metas mínimas y objetivo, protege tus rachas con criterio y "
                    "registra incluso sin conexión."
                ),
                "en": (
                    "Set minimum and target goals, protect streaks thoughtfully and "
                    "keep logging even offline."
                ),
            },
            "differentiators": [
                {
                    "code": "offline_first",
                    "title": {"es": "Offline-first real", "en": "Truly offline-first"},
                    "description": {
                        "es": "Registra hábitos y sesiones sin internet; todo sincroniza al volver.",
                        "en": "Log habits and sessions without internet; everything syncs when back.",
                    },
                },
                {
                    "code": "flexible_goals",
                    "title": {"es": "Metas mínimas y objetivo", "en": "Minimum and target goals"},
                    "description": {
                        "es": "Distingue el mínimo viable del día ideal para sostener el hábito.",
                        "en": "Separate your daily minimum from your ideal target to stay consistent.",
                    },
                },
                {
                    "code": "privacy_by_design",
                    "title": {"es": "Privacidad por diseño", "en": "Privacy by design"},
                    "description": {
                        "es": "Exporta o elimina tus datos en cualquier momento sin fricción.",
                        "en": "Export or delete your data at any time with zero friction.",
                    },
                },
            ],
            "audiences": [
                {
                    "code": "makers_and_devs",
                    "title": {"es": "Profesionales y creadores", "en": "Makers and professionals"},
                    "description": {
                        "es": "Quienes buscan hábitos medibles conectados a su calendario y bloques de foco.",
                        "en": "People who want measurable habits linked to their calendar and focus blocks.",
                    },
                },
                {
                    "code": "students",
                    "title": {
                        "es": "Estudiantes y autodidactas",
                        "en": "Students and self-learners",
                    },
                    "description": {
                        "es": "Rutinas de estudio constantes con temporizador y seguimiento semanal.",
                        "en": "Consistent study routines with a focus timer and weekly tracking.",
                    },
                },
            ],
        },
        "announcement": None,
    }


INITIAL_FEATURES: list[dict[str, Any]] = [
    {
        "code": "habit_tracking",
        "category": "habits",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 10,
        "name": {"es": "Seguimiento flexible de hábitos", "en": "Flexible habit tracking"},
        "summary": {
            "es": "Hábitos diarios, semanales o por frecuencia con meta mínima y objetivo.",
            "en": "Daily, weekly or custom-frequency habits with minimum and target goals.",
        },
        "description": {
            "es": (
                "Registra hábitos binarios, cuantitativos o por tiempo. Cada periodo evalúa "
                "tu mínimo y tu meta objetivo para mantener constancia realista."
            ),
            "en": (
                "Track boolean, quantitative or time-based habits. Each period evaluates "
                "your minimum and target goals to keep consistency realistic."
            ),
        },
        "docs_path": "/guide/habits",
    },
    {
        "code": "focus_timer",
        "category": "focus",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 20,
        "name": {"es": "Temporizador de enfoque", "en": "Focus timer"},
        "summary": {
            "es": "Sesiones tipo Pomodoro o bloques libres vinculados a tus hábitos de tiempo.",
            "en": "Pomodoro or custom focus blocks linked directly to your time-based habits.",
        },
        "description": {
            "es": (
                "Inicia bloques de concentración con presets personalizables. Al completar "
                "una sesión, el tiempo se registra automáticamente en el hábito vinculado."
            ),
            "en": (
                "Run concentration blocks with customizable presets. Completed sessions "
                "automatically log time to the linked habit."
            ),
        },
        "docs_path": "/guide/focus",
    },
    {
        "code": "offline_sync",
        "category": "offline",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 30,
        "name": {"es": "Modo offline y sincronización", "en": "Offline mode and sync"},
        "summary": {
            "es": "PWA instalable que guarda tus registros localmente y sincroniza sin perder datos.",
            "en": "Installable PWA that stores your logs locally and syncs reliably.",
        },
        "description": {
            "es": (
                "Trabaja sin conexión desde móvil o escritorio. Los cambios se encolan de "
                "forma segura y se sincronizan al recuperar conectividad."
            ),
            "en": (
                "Work offline on mobile or desktop. Changes are queued safely and synced "
                "as soon as connectivity returns."
            ),
        },
        "docs_path": "/guide/offline",
    },
    {
        "code": "google_calendar_sync",
        "category": "integrations",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 40,
        "name": {"es": "Integración con Google Calendar", "en": "Google Calendar integration"},
        "summary": {
            "es": "Conecta eventos de tu calendario en modo solo lectura para organizar tus bloques.",
            "en": "Connect read-only calendar events to align habits with your schedule.",
        },
        "description": {
            "es": (
                "Visualiza tus eventos recurrentes junto a tus hábitos y sesiones de foco "
                "con tokens cifrados en reposo."
            ),
            "en": (
                "View recurring events alongside your habits and focus sessions "
                "with tokens encrypted at rest."
            ),
        },
        "docs_path": "/guide/calendar",
    },
    {
        "code": "streaks_and_coins",
        "category": "gamification",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": False,
        "sort_order": 50,
        "name": {"es": "Rachas, monedas y congeladores", "en": "Streaks, coins and freezes"},
        "summary": {
            "es": "Gana monedas al cumplir tus metas y protege rachas en días imprevistos.",
            "en": "Earn coins for meeting goals and protect streaks on unexpected days.",
        },
        "description": {
            "es": (
                "Sistema de gamificación sobrio que recompensa tu constancia y te permite "
                "adquirir congeladores de racha dentro de la ventana permitida."
            ),
            "en": (
                "Calm gamification that rewards consistency and lets you acquire "
                "streak freezes within the allowed protection window."
            ),
        },
        "docs_path": "/guide/gamification",
    },
    {
        "code": "reports_and_export",
        "category": "reports",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": False,
        "sort_order": 60,
        "name": {"es": "Reportes y portabilidad de datos", "en": "Reports and data portability"},
        "summary": {
            "es": "Métricas claras de cumplimiento, importación CSV y exportación completa.",
            "en": "Clear completion metrics, CSV import and full data export.",
        },
        "description": {
            "es": (
                "Analiza tu progreso por categoría y periodo, importa tu historial y "
                "descarga tus datos cuando lo necesites."
            ),
            "en": (
                "Review progress by category and period, import history and "
                "download a full copy of your data anytime."
            ),
        },
        "docs_path": "/guide/reports",
    },
]

INITIAL_PLANS: list[dict[str, Any]] = [
    {
        "code": "free",
        "status": PlanStatus.ACTIVE,
        "is_featured": True,
        "sort_order": 10,
        "name": {"es": "Gratis", "en": "Free"},
        "description": {
            "es": "Todo lo esencial para construir hábitos sostenibles desde el primer día.",
            "en": "Everything essential to build sustainable habits from day one.",
        },
        "badge": {"es": "Disponible hoy", "en": "Available now"},
        "pricing_mode": PricingMode.FREE,
        "prices": [
            {
                "currency": CurrencyCode.COP,
                "interval": BillingInterval.MONTH,
                "amount": Decimal("0.00"),
                "launch_amount": None,
            },
            {
                "currency": CurrencyCode.USD,
                "interval": BillingInterval.MONTH,
                "amount": Decimal("0.00"),
                "launch_amount": None,
            },
        ],
        "limits": [
            {
                "key": "max_active_habits",
                "value": None,
                "value_type": LimitValueType.INTEGER,
                "label": {"es": "Hábitos activos ilimitados", "en": "Unlimited active habits"},
            },
            {
                "key": "offline_sync",
                "value": True,
                "value_type": LimitValueType.BOOLEAN,
                "label": {"es": "Modo offline y sincronización", "en": "Offline mode and sync"},
            },
            {
                "key": "google_calendar_sync",
                "value": True,
                "value_type": LimitValueType.BOOLEAN,
                "label": {"es": "Integración con Google Calendar", "en": "Google Calendar sync"},
            },
        ],
        "feature_codes": [
            "habit_tracking",
            "focus_timer",
            "offline_sync",
            "google_calendar_sync",
            "streaks_and_coins",
            "reports_and_export",
        ],
        "cta_label": {"es": "Empezar gratis", "en": "Start for free"},
    },
]

INITIAL_FAQS: list[dict[str, Any]] = [
    {
        "code": "works_offline",
        "category": FaqCategory.OFFLINE,
        "surfaces": [FaqSurface.LANDING, FaqSurface.DOCS],
        "is_published": True,
        "sort_order": 10,
        "question": {
            "es": "¿Funciona sin conexión a internet?",
            "en": "Does it work without an internet connection?",
        },
        "answer": {
            "es": (
                "Sí. Es una PWA offline-first: puedes registrar hábitos y sesiones sin internet "
                "y los cambios se sincronizan automáticamente al reconectarte."
            ),
            "en": (
                "Yes. It is an offline-first PWA: you can log habits and focus sessions offline "
                "and changes sync automatically once you reconnect."
            ),
        },
    },
    {
        "code": "data_privacy",
        "category": FaqCategory.PRIVACY,
        "surfaces": [FaqSurface.LANDING, FaqSurface.DOCS],
        "is_published": True,
        "sort_order": 20,
        "question": {
            "es": "¿Puedo exportar o eliminar mis datos?",
            "en": "Can I export or delete my data?",
        },
        "answer": {
            "es": (
                "Sí. Desde tu cuenta puedes solicitar una exportación completa de tus datos "
                "o programar la eliminación de tu cuenta con un periodo de gracia."
            ),
            "en": (
                "Yes. From your account you can request a full data export or schedule "
                "account deletion with a grace period."
            ),
        },
    },
    {
        "code": "calendar_permissions",
        "category": FaqCategory.CALENDAR,
        "surfaces": [FaqSurface.LANDING, FaqSurface.DOCS],
        "is_published": True,
        "sort_order": 30,
        "question": {
            "es": "¿Qué permisos solicita la conexión con Google Calendar?",
            "en": "What permissions does Google Calendar integration require?",
        },
        "answer": {
            "es": (
                "Solo acceso de lectura a tu calendario (calendar.readonly). "
                "Nunca modificamos ni eliminamos tus eventos y puedes desconectarlo cuando quieras."
            ),
            "en": (
                "Read-only access to your calendar (calendar.readonly). "
                "We never modify or delete your events and you can disconnect anytime."
            ),
        },
    },
]


class Command(BaseCommand):
    help = "Seed initial product catalog records (idempotent; skips existing records)."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        app_name = settings.APP_NAME
        profile, created = ProductProfile.objects.get_or_create(
            singleton_key="default",
            defaults=_initial_profile_defaults(app_name),
        )
        if created:
            CatalogChangeLog.objects.create(
                actor_type=CatalogChangeLog.ActorType.SEED,
                actor_ref="seed_catalog",
                resource_type="product",
                resource_code=profile.slug,
                action=CatalogChangeLog.Action.CREATE,
            )

        features_by_code: dict[str, CatalogFeature] = {}
        created_features = 0
        for item in INITIAL_FEATURES:
            code = item["code"]
            defaults = {k: v for k, v in item.items() if k != "code"}
            feature, feat_created = CatalogFeature.objects.get_or_create(
                code=code, defaults=defaults
            )
            features_by_code[code] = feature
            if feat_created:
                created_features += 1

        created_plans = 0
        for item in INITIAL_PLANS:
            code = item["code"]
            plan, plan_created = CatalogPlan.objects.get_or_create(
                code=code,
                defaults={
                    "status": item["status"],
                    "is_featured": item["is_featured"],
                    "sort_order": item["sort_order"],
                    "name": item["name"],
                    "description": item["description"],
                    "badge": item["badge"],
                    "pricing_mode": item["pricing_mode"],
                    "limits": item["limits"],
                    "cta_label": item["cta_label"],
                },
            )
            if plan_created:
                created_plans += 1
                for price in item["prices"]:
                    CatalogPlanPrice.objects.create(plan=plan, **price)
                for idx, feat_code in enumerate(item["feature_codes"]):
                    if feat_code in features_by_code:
                        CatalogPlanFeature.objects.create(
                            plan=plan, feature=features_by_code[feat_code], sort_order=idx
                        )

        created_faqs = 0
        for item in INITIAL_FAQS:
            code = item["code"]
            defaults = {k: v for k, v in item.items() if k != "code"}
            _, faq_created = CatalogFaq.objects.get_or_create(code=code, defaults=defaults)
            if faq_created:
                created_faqs += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Catalog seed complete: profile={'created' if created else 'exists'}, "
                f"features=+{created_features}, plans=+{created_plans}, faqs=+{created_faqs}"
            )
        )
