from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.core.models import (
    FeatureFlag,
    ModuleRegistry,
    PlatformPolicy,
    PlatformSetting,
    SettingCategory,
)
from apps.core.services import (
    FeatureFlagService,
    ModuleRegistryService,
    PolicyService,
    SettingsService,
)

CATEGORIES = [
    ("general", "General", 10),
    ("branding", "Branding", 20),
    ("localization-defaults", "Localization Defaults", 30),
    ("regional-defaults", "Regional Defaults", 40),
    ("platform-availability", "Platform Availability", 50),
    ("api", "API", 60),
    ("security-defaults", "Security Defaults", 70),
    ("media-defaults", "Media Defaults", 80),
    ("notification-defaults", "Notification Defaults", 90),
    ("operational-settings", "Operational Settings", 100),
    ("maintenance", "Maintenance", 110),
]

SETTINGS = [
    (
        "platform.name",
        "Platform name",
        "Waza Elimu",
        "general",
        "string",
        True,
        {"min_length": 1, "max_length": 120},
    ),
    (
        "platform.legal_name",
        "Platform legal name",
        "Waza Elimu",
        "general",
        "string",
        False,
        {"max_length": 180},
    ),
    (
        "platform.description",
        "Platform description",
        "Digital learning and content marketplace for Tanzania.",
        "general",
        "string",
        True,
        {"max_length": 500},
    ),
    (
        "platform.logo_reference",
        "Platform logo reference",
        "",
        "branding",
        "string",
        True,
        {"max_length": 500},
    ),
    (
        "platform.favicon_reference",
        "Platform favicon reference",
        "",
        "branding",
        "string",
        True,
        {"max_length": 500},
    ),
    (
        "platform.public_website_url",
        "Public website URL",
        "http://localhost:3000",
        "api",
        "url",
        True,
        {},
    ),
    ("platform.api_base_url", "API base URL", "http://localhost:8000", "api", "url", True, {}),
    (
        "platform.support_email",
        "Support email reference",
        "support@wazaelimu.local",
        "general",
        "email",
        True,
        {},
    ),
    (
        "platform.support_phone",
        "Support phone reference",
        "+255000000000",
        "general",
        "string",
        True,
        {"max_length": 32},
    ),
    (
        "platform.default_language",
        "Default language",
        "en",
        "localization-defaults",
        "enum",
        True,
        {"choices": ["en", "sw"]},
    ),
    (
        "platform.default_locale",
        "Default locale",
        "en-TZ",
        "localization-defaults",
        "string",
        True,
        {"max_length": 20},
    ),
    (
        "platform.default_timezone",
        "Default timezone",
        "Africa/Dar_es_Salaam",
        "regional-defaults",
        "string",
        True,
        {"max_length": 80},
    ),
    (
        "platform.default_currency",
        "Default currency code",
        "TZS",
        "regional-defaults",
        "enum",
        True,
        {"choices": ["TZS", "USD"]},
    ),
    (
        "platform.default_date_format",
        "Default date format",
        "YYYY-MM-DD",
        "localization-defaults",
        "enum",
        True,
        {"choices": ["YYYY-MM-DD", "DD/MM/YYYY"]},
    ),
    (
        "platform.default_time_format",
        "Default time format",
        "24h",
        "localization-defaults",
        "enum",
        True,
        {"choices": ["24h", "12h"]},
    ),
    (
        "platform.status",
        "Platform status",
        "active",
        "platform-availability",
        "enum",
        True,
        {"choices": ["active", "degraded", "maintenance"]},
    ),
    (
        "platform.registration_enabled",
        "Registration availability",
        True,
        "platform-availability",
        "boolean",
        True,
        {},
    ),
    (
        "platform.creator_onboarding_enabled",
        "Creator onboarding availability",
        False,
        "platform-availability",
        "boolean",
        True,
        {},
    ),
    (
        "platform.public_catalogue_enabled",
        "Public catalogue availability",
        True,
        "platform-availability",
        "boolean",
        True,
        {},
    ),
    (
        "platform.maintenance_mode_enabled",
        "Maintenance mode configuration",
        False,
        "maintenance",
        "boolean",
        True,
        {},
    ),
    (
        "platform.api_rate_limit_per_minute",
        "Default API rate limit",
        600,
        "api",
        "integer",
        False,
        {"minimum": 1, "maximum": 100000},
    ),
]

MODULES = [
    {
        "code": "core",
        "name": "Core System & Platform Management",
        "description": "Foundational configuration, feature flags, module registry, policies and maintenance management.",
        "version": "1.0.0",
        "group": "core_foundation",
        "app_label": "apps.core",
        "installation_status": "installed",
        "operational_status": "operational",
        "is_enabled": True,
        "is_critical": True,
        "initialization_status": "initialized",
        "display_order": 1,
        "api_namespace": "core",
        "documentation_reference": "docs/architecture/module-01-core-architecture.md",
    },
    {
        "code": "identity",
        "name": "Identity & Authentication",
        "description": "Reserved for Module 02. Only the migration-safe user foundation exists.",
        "group": "identity_access",
        "app_label": "apps.identity",
        "installation_status": "reserved",
        "operational_status": "not_installed",
        "display_order": 2,
        "dependencies": ["core"],
    },
    {
        "code": "access-control",
        "name": "Roles, Permissions & Access Control",
        "description": "Reserved for Module 03.",
        "group": "identity_access",
        "app_label": "apps.access_control",
        "installation_status": "reserved",
        "operational_status": "not_installed",
        "display_order": 3,
        "dependencies": ["core", "identity"],
    },
    {
        "code": "notifications",
        "name": "Notifications",
        "description": "Reserved integration point for Module 07.",
        "group": "operations",
        "app_label": "apps.notifications",
        "installation_status": "reserved",
        "operational_status": "not_installed",
        "display_order": 7,
        "dependencies": ["core", "identity"],
    },
    {
        "code": "central-audit",
        "name": "Central Audit Trail",
        "description": "Reserved integration point for Module 44.",
        "group": "operations",
        "app_label": "apps.audit",
        "installation_status": "reserved",
        "operational_status": "not_installed",
        "display_order": 44,
        "dependencies": ["core", "identity", "access-control"],
    },
    {
        "code": "localization-currency",
        "name": "Localization & Multi-Currency",
        "description": "Reserved integration point for Module 48.",
        "group": "core_foundation",
        "app_label": "apps.localization",
        "installation_status": "reserved",
        "operational_status": "not_installed",
        "display_order": 48,
        "dependencies": ["core"],
    },
    {
        "code": "monitoring-health",
        "name": "Monitoring & Health Management",
        "description": "Reserved integration point for Module 50.",
        "group": "operations",
        "app_label": "apps.monitoring",
        "installation_status": "reserved",
        "operational_status": "not_installed",
        "display_order": 50,
        "dependencies": ["core"],
    },
]

POLICIES = [
    (
        "platform.registration",
        "Platform registration policy",
        "registration",
        {
            "allow_public_registration": True,
            "require_verification": True,
            "allowed_email_domains": [],
        },
    ),
    (
        "platform.creator_onboarding",
        "Creator onboarding policy",
        "creator_onboarding",
        {"enabled": False, "requires_approval": True, "minimum_age": 18},
    ),
    (
        "platform.maintenance_access",
        "Maintenance access policy",
        "maintenance_access",
        {"allow_staff_bypass": True, "bypass_permission": "core.activate_maintenance"},
    ),
    (
        "platform.availability",
        "Default platform availability policy",
        "platform_availability",
        {"public_catalogue": True},
    ),
]

FEATURE_FLAGS = [
    {
        "key": "core.public-api",
        "name": "Core public API",
        "description": "Expose approved public platform configuration.",
        "is_enabled": True,
        "environment": "all",
        "rollout_percentage": 100,
        "targeting_rules": {},
        "default_value": False,
        "is_public": True,
    },
    {
        "key": "core.registration",
        "name": "Registration entry points",
        "description": "Controls public registration availability independently of authorization.",
        "is_enabled": True,
        "environment": "all",
        "rollout_percentage": 100,
        "targeting_rules": {},
        "default_value": False,
        "is_public": True,
    },
    {
        "key": "core.maintenance-bypass",
        "name": "Maintenance operational bypass",
        "description": "Internal operational bypass capability. It is not an authorization control.",
        "is_enabled": True,
        "environment": "all",
        "rollout_percentage": 100,
        "targeting_rules": {"audit_evaluations": True},
        "default_value": False,
        "is_public": False,
    },
]


class Command(BaseCommand):
    help = "Bootstrap Module 01 core configuration in an idempotent, non-destructive way."

    def handle(self, *args, **options):
        summary = {
            "categories_created": 0,
            "settings_created": 0,
            "modules_registered": 0,
            "policies_created": 0,
            "flags_created": 0,
            "skipped_existing": 0,
        }

        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()

        categories = {}
        with transaction.atomic():
            for slug, name, order in CATEGORIES:
                category, created = SettingCategory.objects.get_or_create(
                    slug=slug,
                    defaults={
                        "name": name,
                        "description": f"{name} configuration.",
                        "display_order": order,
                        "is_system": True,
                    },
                )
                categories[slug] = category
                summary["categories_created" if created else "skipped_existing"] += 1

        settings_service = SettingsService()
        for key, name, value, category_slug, data_type, is_public, schema in SETTINGS:
            if PlatformSetting.objects.filter(key=key).exists():
                summary["skipped_existing"] += 1
                continue
            settings_service.create_setting(
                {
                    "category": categories[category_slug],
                    "key": key,
                    "name": name,
                    "description": name,
                    "data_type": data_type,
                    "default_value": value,
                    "current_value": value,
                    "validation_schema": schema,
                    "is_public": is_public,
                    "is_editable": True,
                    "is_required": key
                    in {"platform.name", "platform.default_timezone", "platform.default_currency"},
                    "change_reason": "Core bootstrap initialization.",
                    "source": "bootstrap",
                },
                actor=None,
            )
            summary["settings_created"] += 1

        registry_service = ModuleRegistryService()
        for module_data in MODULES:
            existed = ModuleRegistry.objects.filter(code=module_data["code"]).exists()
            registry_service.register_module(dict(module_data), actor=None)
            summary["skipped_existing" if existed else "modules_registered"] += 1

        policy_service = PolicyService()
        for key, name, policy_type, configuration in POLICIES:
            if PlatformPolicy.objects.filter(key=key).exists():
                summary["skipped_existing"] += 1
                continue
            policy_service.create_or_update_policy(
                {
                    "key": key,
                    "name": name,
                    "description": name,
                    "policy_type": policy_type,
                    "configuration": configuration,
                },
                actor=None,
                reason="Core bootstrap initialization.",
            )
            summary["policies_created"] += 1

        flag_service = FeatureFlagService()
        for flag_data in FEATURE_FLAGS:
            if FeatureFlag.objects.filter(key=flag_data["key"]).exists():
                summary["skipped_existing"] += 1
                continue
            flag_service.create_or_update_flag(flag_data, actor=None)
            summary["flags_created"] += 1

        dependency_report = ModuleRegistryService().detect_circular_dependencies()
        self.stdout.write(self.style.SUCCESS("Core bootstrap completed."))
        for key, value in summary.items():
            self.stdout.write(f"  {key}: {value}")
        self.stdout.write(f"  circular_dependencies: {len(dependency_report)}")
