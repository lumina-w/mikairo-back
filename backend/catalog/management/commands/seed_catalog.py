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
            "es": "Hábitos diarios, semanales o personalizados con meta mínima y objetivo.",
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
        "code": "quit_habits",
        "category": "habits",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 20,
        "name": {"es": "Hábitos para dejar", "en": "Quit habits"},
        "summary": {
            "es": "Contador de días limpios y registro de recaídas sin culpa ni castigos.",
            "en": "Clean-day counter and relapse logging without guilt or punishment.",
        },
        "description": {
            "es": (
                "Acompaña los hábitos que quieres abandonar con historial de días limpios, "
                "notas de contexto y visibilidad real de tu evolución."
            ),
            "en": (
                "Track habits you want to quit with clean-day counters, context notes "
                "and honest visibility into your progress."
            ),
        },
        "docs_path": "/guide/habits",
    },
    {
        "code": "focus_timer",
        "category": "focus",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 30,
        "name": {"es": "Sesiones de enfoque integradas", "en": "Integrated focus sessions"},
        "summary": {
            "es": "Temporizador Pomodoro o bloques libres vinculados a tus hábitos de tiempo.",
            "en": "Pomodoro timer or custom focus blocks linked to your time-based habits.",
        },
        "description": {
            "es": (
                "Inicia bloques de concentración con presets personalizables. Al completar "
                "una sesión, el tiempo se registra automáticamente como evidencia en el hábito."
            ),
            "en": (
                "Run concentration blocks with customizable presets. Completed sessions "
                "automatically log time as evidence in the linked habit."
            ),
        },
        "docs_path": "/guide/focus",
    },
    {
        "code": "google_calendar_sync",
        "category": "integrations",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 40,
        "name": {
            "es": "Google Calendar (planeado vs. realizado)",
            "en": "Google Calendar (planned vs. actual)",
        },
        "summary": {
            "es": "Conecta tu calendario en solo lectura para comparar tus bloques contra lo cumplido.",
            "en": "Connect your calendar read-only to compare scheduled blocks against actual execution.",
        },
        "description": {
            "es": (
                "Vincula eventos recurrentes de tu calendario con tus hábitos y sesiones de enfoque, "
                "con tokens cifrados en reposo y sin modificar nunca tus eventos."
            ),
            "en": (
                "Link recurring calendar events with your habits and focus sessions, "
                "with tokens encrypted at rest and zero modifications to your calendar."
            ),
        },
        "docs_path": "/guide/calendar",
    },
    {
        "code": "offline_sync",
        "category": "offline",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 50,
        "name": {"es": "Modo offline y PWA instalable", "en": "Offline mode and installable PWA"},
        "summary": {
            "es": "Registra hábitos y sesiones sin internet; todo sincroniza al reconectarte.",
            "en": "Log habits and focus sessions offline; everything syncs when you reconnect.",
        },
        "description": {
            "es": (
                "Instálala en iPhone, Android o escritorio. Tus cambios se guardan localmente "
                "y se sincronizan de forma segura apenas vuelve la conexión."
            ),
            "en": (
                "Install it on iPhone, Android or desktop. Changes are stored locally "
                "and synced safely as soon as connectivity returns."
            ),
        },
        "docs_path": "/guide/offline",
    },
    {
        "code": "weekly_reports",
        "category": "reports",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": True,
        "sort_order": 60,
        "name": {"es": "Dashboard y reporte semanal", "en": "Dashboard and weekly report"},
        "summary": {
            "es": "Mapa de calor de constancia, cumplimiento por categoría y resumen semanal.",
            "en": "Consistency heatmap, completion by category and weekly progress summary.",
        },
        "description": {
            "es": (
                "Visualiza 30 semanas de constancia, horas planeadas frente a registradas "
                "y qué hábitos lideraron o necesitan ajuste cada semana."
            ),
            "en": (
                "View 30 weeks of consistency, planned versus logged hours "
                "and which habits led or need attention each week."
            ),
        },
        "docs_path": "/guide/reports",
    },
    {
        "code": "streaks_and_coins",
        "category": "gamification",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": False,
        "sort_order": 70,
        "name": {
            "es": "Rachas, hitos, monedas y protectores",
            "en": "Streaks, milestones, coins and freezes",
        },
        "summary": {
            "es": "Gana monedas al cumplir tus metas y protege rachas en días imprevistos.",
            "en": "Earn coins for meeting goals and protect streaks on unexpected days.",
        },
        "description": {
            "es": (
                "Sistema de gamificación sobrio que celebra tu constancia y te permite "
                "adquirir protectores de racha dentro de la ventana permitida."
            ),
            "en": (
                "Calm gamification that celebrates consistency and lets you acquire "
                "streak freezes within the allowed protection window."
            ),
        },
        "docs_path": "/guide/gamification",
    },
    {
        "code": "data_portability",
        "category": "privacy",
        "status": FeatureStatus.AVAILABLE,
        "is_highlighted": False,
        "sort_order": 80,
        "name": {
            "es": "Importación CSV, exportación y privacidad",
            "en": "CSV import, export and privacy",
        },
        "summary": {
            "es": "Importa tu historial, exporta todos tus datos o elimina tu cuenta cuando quieras.",
            "en": "Import history, export all your data or delete your account anytime.",
        },
        "description": {
            "es": (
                "Tus datos siempre son tuyos: exportación completa y eliminación con periodo "
                "de gracia incluidos gratis en todos los planes, más importación CSV en Pro."
            ),
            "en": (
                "Your data always belongs to you: full data export and grace-period deletion "
                "included free on every plan, plus CSV history import on Pro."
            ),
        },
        "docs_path": "/guide/privacy",
    },
    {
        "code": "calendar_projects_tasks",
        "category": "roadmap",
        "status": FeatureStatus.COMING_SOON,
        "is_highlighted": False,
        "sort_order": 90,
        "name": {
            "es": "Proyectos y tareas en el calendario",
            "en": "Projects and tasks on your calendar",
        },
        "summary": {
            "es": "Conecta tareas concretas a tus bloques del calendario y sesiones de enfoque.",
            "en": "Attach concrete tasks to your calendar blocks and focus sessions.",
        },
        "description": {
            "es": (
                "Organiza proyectos y tareas directamente dentro de tus bloques planeados "
                "para saber exactamente qué ejecutar en cada sesión de enfoque."
            ),
            "en": (
                "Organize projects and tasks directly inside your scheduled blocks "
                "so you know exactly what to work on in each focus session."
            ),
        },
        "docs_path": None,
    },
]

INITIAL_PLANS: list[dict[str, Any]] = [
    {
        "code": "free",
        "status": PlanStatus.ACTIVE,
        "is_featured": False,
        "sort_order": 10,
        "name": {"es": "Gratis", "en": "Free"},
        "description": {
            "es": "Empieza a construir constancia con metas mínimas desde el primer día.",
            "en": "Start building consistency with minimum goals from day one.",
        },
        "badge": None,
        "pricing_mode": PricingMode.FREE,
        "prices": [
            {
                "currency": CurrencyCode.COP,
                "interval": BillingInterval.MONTH,
                "amount": Decimal("0.00"),
                "launch_amount": None,
            },
            {
                "currency": CurrencyCode.COP,
                "interval": BillingInterval.YEAR,
                "amount": Decimal("0.00"),
                "launch_amount": None,
            },
            {
                "currency": CurrencyCode.USD,
                "interval": BillingInterval.MONTH,
                "amount": Decimal("0.00"),
                "launch_amount": None,
            },
            {
                "currency": CurrencyCode.USD,
                "interval": BillingInterval.YEAR,
                "amount": Decimal("0.00"),
                "launch_amount": None,
            },
        ],
        "limits": [
            {
                "key": "max_active_habits",
                "value": 5,
                "value_type": LimitValueType.INTEGER,
                "label": {"es": "Hasta 5 hábitos activos", "en": "Up to 5 active habits"},
            },
            {
                "key": "history_days",
                "value": 30,
                "value_type": LimitValueType.INTEGER,
                "label": {
                    "es": "Historial de los últimos 30 días",
                    "en": "Last 30 days of history",
                },
            },
            {
                "key": "offline_sync",
                "value": True,
                "value_type": LimitValueType.BOOLEAN,
                "label": {
                    "es": "Modo offline y PWA instalable",
                    "en": "Offline mode and installable PWA",
                },
            },
            {
                "key": "google_calendar_sync",
                "value": False,
                "value_type": LimitValueType.BOOLEAN,
                "label": {
                    "es": "Integración con Google Calendar",
                    "en": "Google Calendar integration",
                },
            },
            {
                "key": "csv_import",
                "value": False,
                "value_type": LimitValueType.BOOLEAN,
                "label": {"es": "Importación de historial CSV", "en": "CSV history import"},
            },
        ],
        "feature_codes": [
            "habit_tracking",
            "quit_habits",
            "focus_timer",
            "offline_sync",
            "streaks_and_coins",
            "data_portability",
        ],
        "cta_label": {"es": "Empezar gratis", "en": "Start for free"},
    },
    {
        "code": "pro",
        "status": PlanStatus.ACTIVE,
        "is_featured": True,
        "sort_order": 20,
        "name": {"es": "Pro", "en": "Pro"},
        "description": {
            "es": "Conecta tu calendario, mide tus sesiones de enfoque y compara lo planeado contra lo realizado.",
            "en": "Connect your calendar, measure focus sessions and compare planned versus actual progress.",
        },
        "badge": {"es": "Precio de lanzamiento", "en": "Launch price"},
        "pricing_mode": PricingMode.PAID,
        "prices": [
            {
                "currency": CurrencyCode.COP,
                "interval": BillingInterval.MONTH,
                "amount": Decimal("19900.00"),
                "launch_amount": Decimal("12900.00"),
            },
            {
                "currency": CurrencyCode.COP,
                "interval": BillingInterval.YEAR,
                "amount": Decimal("169900.00"),
                "launch_amount": Decimal("99900.00"),
            },
            {
                "currency": CurrencyCode.USD,
                "interval": BillingInterval.MONTH,
                "amount": Decimal("5.99"),
                "launch_amount": Decimal("3.99"),
            },
            {
                "currency": CurrencyCode.USD,
                "interval": BillingInterval.YEAR,
                "amount": Decimal("49.99"),
                "launch_amount": Decimal("29.99"),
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
                "key": "history_days",
                "value": None,
                "value_type": LimitValueType.INTEGER,
                "label": {
                    "es": "Historial completo y reporte semanal",
                    "en": "Full history and weekly report",
                },
            },
            {
                "key": "offline_sync",
                "value": True,
                "value_type": LimitValueType.BOOLEAN,
                "label": {
                    "es": "Modo offline y PWA instalable",
                    "en": "Offline mode and installable PWA",
                },
            },
            {
                "key": "google_calendar_sync",
                "value": True,
                "value_type": LimitValueType.BOOLEAN,
                "label": {
                    "es": "Integración con Google Calendar (planeado vs. realizado)",
                    "en": "Google Calendar integration (planned vs. actual)",
                },
            },
            {
                "key": "csv_import",
                "value": True,
                "value_type": LimitValueType.BOOLEAN,
                "label": {"es": "Importación de historial CSV", "en": "CSV history import"},
            },
        ],
        "feature_codes": [
            "habit_tracking",
            "quit_habits",
            "focus_timer",
            "google_calendar_sync",
            "offline_sync",
            "weekly_reports",
            "streaks_and_coins",
            "data_portability",
            "calendar_projects_tasks",
        ],
        "cta_label": {"es": "Elegir Pro", "en": "Choose Pro"},
    },
]

INITIAL_FAQS: list[dict[str, Any]] = [
    {
        "code": "pricing_plans",
        "category": FaqCategory.PRICING,
        "surfaces": [FaqSurface.LANDING, FaqSurface.DOCS],
        "is_published": True,
        "sort_order": 5,
        "question": {
            "es": "¿Cuánto cuesta y qué incluye el plan Gratis?",
            "en": "How much does it cost and what is included in Free?",
        },
        "answer": {
            "es": (
                "El plan Gratis incluye hasta 5 hábitos activos, modo offline, rachas y 30 días de "
                "historial sin costo. El plan Pro desbloquea hábitos ilimitados, Google Calendar, "
                "reporte semanal e historial completo con precio especial de lanzamiento desde "
                "$12.900 COP/mes ($3.99 USD/mes) o $99.900 COP/año ($29.99 USD/año)."
            ),
            "en": (
                "The Free plan includes up to 5 active habits, offline mode, streaks and 30 days "
                "of history at no cost. Pro unlocks unlimited habits, Google Calendar, weekly "
                "reports and full history at launch pricing from $3.99 USD/month ($12,900 COP/month) "
                "or $29.99 USD/year ($99,900 COP/year)."
            ),
        },
    },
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
    help = "Seed initial product catalog records (idempotent; skips existing records unless --sync is passed)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--sync",
            action="store_true",
            help="Update existing seeded features, plans, prices and FAQs to match seed defaults.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        sync = bool(options.get("sync"))
        app_name = settings.APP_NAME
        profile_defaults = _initial_profile_defaults(app_name)
        profile, created = ProductProfile.objects.get_or_create(
            singleton_key="default",
            defaults=profile_defaults,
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
        updated_features = 0
        for item in INITIAL_FEATURES:
            code = item["code"]
            defaults = {k: v for k, v in item.items() if k != "code"}
            if sync:
                feature, feat_created = CatalogFeature.objects.update_or_create(
                    code=code, defaults=defaults
                )
                if not feat_created:
                    updated_features += 1
            else:
                feature, feat_created = CatalogFeature.objects.get_or_create(
                    code=code, defaults=defaults
                )
            features_by_code[code] = feature
            if feat_created:
                created_features += 1

        created_plans = 0
        updated_plans = 0
        for item in INITIAL_PLANS:
            code = item["code"]
            plan_defaults = {
                "status": item["status"],
                "is_featured": item["is_featured"],
                "sort_order": item["sort_order"],
                "name": item["name"],
                "description": item["description"],
                "badge": item["badge"],
                "pricing_mode": item["pricing_mode"],
                "limits": item["limits"],
                "cta_label": item["cta_label"],
            }
            if sync:
                plan, plan_created = CatalogPlan.objects.update_or_create(
                    code=code, defaults=plan_defaults
                )
                if not plan_created:
                    updated_plans += 1
            else:
                plan, plan_created = CatalogPlan.objects.get_or_create(
                    code=code, defaults=plan_defaults
                )
            if plan_created or sync:
                if plan_created:
                    created_plans += 1
                plan.prices.all().delete()
                for price in item["prices"]:
                    CatalogPlanPrice.objects.create(plan=plan, **price)
                plan.plan_features.all().delete()
                for idx, feat_code in enumerate(item["feature_codes"]):
                    if feat_code in features_by_code:
                        CatalogPlanFeature.objects.create(
                            plan=plan, feature=features_by_code[feat_code], sort_order=idx
                        )

        created_faqs = 0
        updated_faqs = 0
        for item in INITIAL_FAQS:
            code = item["code"]
            defaults = {k: v for k, v in item.items() if k != "code"}
            if sync:
                _, faq_created = CatalogFaq.objects.update_or_create(code=code, defaults=defaults)
                if not faq_created:
                    updated_faqs += 1
            else:
                _, faq_created = CatalogFaq.objects.get_or_create(code=code, defaults=defaults)
            if faq_created:
                created_faqs += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Catalog seed complete: profile={'created' if created else 'exists'}, "
                f"features=+{created_features}/~{updated_features}, "
                f"plans=+{created_plans}/~{updated_plans}, "
                f"faqs=+{created_faqs}/~{updated_faqs}"
            )
        )
