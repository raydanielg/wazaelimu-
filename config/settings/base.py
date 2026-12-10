from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parents[2]

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, []),
    CSRF_TRUSTED_ORIGINS=(list, []),
)

environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="development-only-insecure-key")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
ENVIRONMENT = env("ENVIRONMENT", default="development")
APP_VERSION = env("APP_VERSION", default="0.1.0")
BUILD_ID = env("BUILD_ID", default="local")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "apps.identity",
    "apps.access_control",
    "apps.users",
    "apps.creators",
    "apps.organizations",
    "apps.notifications",
    "apps.education_structure",
    "apps.resources",
    "apps.media_management",
    "apps.moderation",
    "apps.commerce",
    "apps.payments",
    "apps.entitlements",
    "apps.reader_player",
    "apps.sharing_embedding",
    "apps.ratings_reviews",
    "apps.communication_orchestration",
    "apps.discovery_search",
    "apps.analytics_bi",
    "apps.core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "apps.core.middleware.request_context_middleware.RequestContextMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.middleware.maintenance_middleware.MaintenanceMiddleware",
    "apps.access_control.middleware.authorization_context.AuthorizationContextMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": env.db_url("DATABASE_URL", default="postgres:///waza_elimu"),
}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DATABASE_CONN_MAX_AGE", default=60)

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://127.0.0.1:6379/0"),
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "KEY_PREFIX": env("CACHE_KEY_PREFIX", default="waza_elimu"),
    }
}

AUTH_USER_MODEL = "identity.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

IDENTITY_ACCESS_TOKEN_MINUTES = env.int("IDENTITY_ACCESS_TOKEN_MINUTES", default=10)
IDENTITY_REFRESH_TOKEN_DAYS = env.int("IDENTITY_REFRESH_TOKEN_DAYS", default=7)
IDENTITY_OTP_TTL_SECONDS = env.int("IDENTITY_OTP_TTL_SECONDS", default=600)
IDENTITY_MFA_ENCRYPTION_KEY = env("IDENTITY_MFA_ENCRYPTION_KEY", default="")
IDENTITY_JWT_SIGNING_KEY = env("IDENTITY_JWT_SIGNING_KEY", default="")
IDENTITY_JWT_SIGNING_KEYS = env.list("IDENTITY_JWT_SIGNING_KEYS", default=[])
IDENTITY_JWT_ISSUER = env("IDENTITY_JWT_ISSUER", default="")
IDENTITY_JWT_AUDIENCE = env("IDENTITY_JWT_AUDIENCE", default="")
IDENTITY_SMS_WEBHOOK_URL = env("IDENTITY_SMS_WEBHOOK_URL", default="")
IDENTITY_SMS_API_TOKEN = env("IDENTITY_SMS_API_TOKEN", default="")
IDENTITY_OTP_CONSOLE_DELIVERY = env.bool("IDENTITY_OTP_CONSOLE_DELIVERY", default=DEBUG)
IDENTITY_EXPOSE_DEVELOPMENT_OTP = env.bool("IDENTITY_EXPOSE_DEVELOPMENT_OTP", default=DEBUG)

LANGUAGE_CODE = env("DEFAULT_LANGUAGE", default="en")
TIME_ZONE = env("DEFAULT_TIME_ZONE", default="Africa/Dar_es_Salaam")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATA_UPLOAD_MAX_MEMORY_SIZE = env.int("DATA_UPLOAD_MAX_MEMORY_SIZE", default=10 * 1024 * 1024)

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.identity.middleware.authentication_context.JWTSessionAuthentication",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.standard.StandardResultsPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
        "rest_framework.filters.SearchFilter",
    ],
    "EXCEPTION_HANDLER": "apps.common.responses.standard.core_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/minute",
        "user": "600/minute",
        "payments_status": "6/minute",
        "payments_initiation": "12/minute",
        "payments_webhook": "300/minute",
        "entitlements_access_check": "10/minute",
        "reader_session_create": "20/minute",
        "reader_progress_update": "60/minute",
        "player_session_create": "20/minute",
        "player_heartbeat": "60/minute",
        "sharing_public": "120/minute",
        "ratings_public": "60/minute",
        "review_submit": "10/minute",
        "communication_internal": "60/minute",
        "discovery_search": "60/minute",
        "discovery_suggestions": "120/minute",
        "sharing_configuration": "30/minute",
        "embed_session": "20/minute",
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Waza Elimu API",
    "DESCRIPTION": "Core platform management APIs for Waza Elimu.",
    "VERSION": APP_VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {"PreferredChannelEnum": ["email", "phone"]},
}

NOTIFICATION_INTERNAL_SERVICE_TOKEN = env("NOTIFICATION_INTERNAL_SERVICE_TOKEN", default="")
NOTIFICATION_WEBHOOK_SECRETS = env.dict("NOTIFICATION_WEBHOOK_SECRETS", default={})
NOTIFICATION_PROVIDERS = {
    "email": env("NOTIFICATION_EMAIL_PROVIDER", default="console"),
    "sms": env("NOTIFICATION_SMS_PROVIDER", default="console"),
    "push": env("NOTIFICATION_PUSH_PROVIDER", default="console"),
}
PAYMENTS_COMMERCE_SERVICE_TOKEN = env("PAYMENTS_COMMERCE_SERVICE_TOKEN", default="")
PAYMENTS_ENVIRONMENT = env(
    "PAYMENTS_ENVIRONMENT", default="production" if ENVIRONMENT == "production" else "sandbox"
)
PAYMENTS_WEBHOOK_MAX_BYTES = env.int("PAYMENTS_WEBHOOK_MAX_BYTES", default=1_048_576)
PAYMENTS_STATUS_INQUIRY_MIN_INTERVAL_SECONDS = env.int(
    "PAYMENTS_STATUS_INQUIRY_MIN_INTERVAL_SECONDS", default=30
)
PAYMENTS_AMBIGUOUS_ATTEMPT_AGE_SECONDS = env.int(
    "PAYMENTS_AMBIGUOUS_ATTEMPT_AGE_SECONDS", default=900
)
FRONTEND_BASE_URL = env("FRONTEND_BASE_URL", default="http://localhost:3000")

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://127.0.0.1:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://127.0.0.1:6379/2")
CELERY_TASK_TIME_LIMIT = 60
CELERY_TASK_SOFT_TIME_LIMIT = 45
CELERY_WORKER_MAX_TASKS_PER_CHILD = 500
COMMUNICATION_ORCHESTRATION_MODULE07_HANDOFF_ENABLED = env.bool(
    "COMMUNICATION_ORCHESTRATION_MODULE07_HANDOFF_ENABLED", default=False
)
COMMUNICATION_EVENT_SOURCE_SECRETS = env.dict("COMMUNICATION_EVENT_SOURCE_SECRETS", default={})
CELERY_BEAT_SCHEDULE = {
    "core-activate-due-maintenance": {
        "task": "apps.core.tasks.configuration_tasks.activate_due_maintenance_task",
        "schedule": timedelta(minutes=1),
    },
    "core-expire-maintenance": {
        "task": "apps.core.tasks.configuration_tasks.expire_maintenance_windows_task",
        "schedule": timedelta(minutes=5),
    },
    "core-warm-cache": {
        "task": "apps.core.tasks.configuration_tasks.warm_core_cache_task",
        "schedule": timedelta(minutes=10),
    },
    "core-configuration-integrity": {
        "task": "apps.core.tasks.configuration_tasks.configuration_integrity_check_task",
        "schedule": timedelta(minutes=15),
    },
    "identity-expire-otps": {
        "task": "apps.identity.tasks.otp_tasks.expire_otps_task",
        "schedule": timedelta(minutes=5),
    },
    "identity-expire-sessions": {
        "task": "apps.identity.tasks.session_tasks.expire_sessions_task",
        "schedule": timedelta(minutes=15),
    },
    "identity-clean-reset-grants": {
        "task": "apps.identity.tasks.security_tasks.clean_expired_reset_grants_task",
        "schedule": timedelta(hours=1),
    },
    "notifications-process-outbox": {
        "task": "notifications.process_outbox",
        "schedule": timedelta(seconds=30),
    },
    "notifications-execute-schedules": {
        "task": "notifications.execute_schedules",
        "schedule": timedelta(minutes=1),
    },
    "notifications-cleanup-expired": {
        "task": "notifications.cleanup_expired",
        "schedule": timedelta(minutes=15),
    },
    "notifications-retry-failed": {
        "task": "notifications.retry_failed",
        "schedule": timedelta(minutes=5),
    },
    "media-cleanup-expired-uploads": {
        "task": "apps.media_management.tasks.cleanup_expired_uploads_task",
        "schedule": timedelta(minutes=15),
    },
    "media-reconcile-processing-jobs": {
        "task": "apps.media_management.tasks.reconcile_media_processing_jobs_task",
        "schedule": timedelta(minutes=10),
    },
    "payments-retry-webhooks": {
        "task": "payments.retry_webhook_events",
        "schedule": timedelta(minutes=1),
    },
    "payments-dispatch-events": {
        "task": "payments.dispatch_pending_event_outbox",
        "schedule": timedelta(seconds=30),
    },
    "communication-ingest-payment-events": {
        "task": "communication_orchestration.ingest_payment_events",
        "schedule": timedelta(minutes=1),
    },
    "communication-process-intents": {
        "task": "communication_orchestration.process_pending_intents",
        "schedule": timedelta(minutes=1),
    },
    "discovery-index-resource-events": {
        "task": "discovery_search.index_resource_events",
        "schedule": timedelta(minutes=1),
    },
    "analytics-poll-trusted-sources": {
        "task": "analytics_bi.poll_trusted_sources",
        "schedule": timedelta(minutes=1),
    },
    "analytics-aggregate-recent-days": {
        "task": "analytics_bi.aggregate_recent_days",
        "schedule": timedelta(minutes=15),
    },
    "analytics-build-trending-snapshots": {
        "task": "analytics_bi.build_trending_snapshots",
        "schedule": timedelta(hours=1),
    },
    "analytics-calculate-daily-kpis": {
        "task": "analytics_bi.calculate_daily_kpis",
        "schedule": timedelta(days=1),
    },
    "payments-reconcile-ambiguous": {
        "task": "payments.reconcile_ambiguous_attempts",
        "schedule": timedelta(minutes=5),
    },
    "entitlements-expire": {
        "task": "entitlements.expire_due",
        "schedule": timedelta(minutes=5),
    },
    "entitlements-payments-events": {
        "task": "entitlements.process_payment_events",
        "schedule": timedelta(seconds=30),
    },
    "entitlements-refund-events": {
        "task": "entitlements.process_refund_events",
        "schedule": timedelta(seconds=30),
    },
    "entitlements-resource-events": {
        "task": "entitlements.process_resource_events",
        "schedule": timedelta(seconds=30),
    },
    "entitlements-library-projection": {
        "task": "entitlements.verify_library_projection",
        "schedule": timedelta(minutes=15),
    },
    "reader-player-expire-idle-sessions": {
        "task": "reader_player.expire_idle_sessions",
        "schedule": timedelta(minutes=5),
    },
}


# Media Management (Module 10). Storage credentials stay environment-based.
MEDIA_STORAGE_PROVIDER = env("MEDIA_STORAGE_PROVIDER", default="local")
MEDIA_STORAGE_ROOT = env("MEDIA_STORAGE_ROOT", default=str(BASE_DIR / "var" / "media"))
MEDIA_UPLOAD_SESSION_HOURS = env.int("MEDIA_UPLOAD_SESSION_HOURS", default=24)
MEDIA_UPLOAD_CHUNK_SIZE = env.int("MEDIA_UPLOAD_CHUNK_SIZE", default=4 * 1024 * 1024)
MEDIA_MAX_ACTIVE_UPLOADS_PER_USER = env.int("MEDIA_MAX_ACTIVE_UPLOADS_PER_USER", default=20)
MEDIA_MAX_UPLOAD_SIZE = env.int("MEDIA_MAX_UPLOAD_SIZE", default=2 * 1024 * 1024 * 1024)
MEDIA_SCANNER_PROVIDER = env("MEDIA_SCANNER_PROVIDER", default="unavailable")
MEDIA_DELIVERY_TOKEN_SECONDS = env.int("MEDIA_DELIVERY_TOKEN_SECONDS", default=300)
MEDIA_IMAGE_MAX_PIXELS = env.int("MEDIA_IMAGE_MAX_PIXELS", default=80_000_000)
MEDIA_PDF_MAX_PAGES = env.int("MEDIA_PDF_MAX_PAGES", default=2000)
MEDIA_S3_BUCKET = env("MEDIA_S3_BUCKET", default="")
MEDIA_S3_ENDPOINT_URL = env("MEDIA_S3_ENDPOINT_URL", default="")
MEDIA_S3_REGION = env("MEDIA_S3_REGION", default="")
MEDIA_S3_ACCESS_KEY_ID = env("MEDIA_S3_ACCESS_KEY_ID", default="")
MEDIA_S3_SECRET_ACCESS_KEY = env("MEDIA_S3_SECRET_ACCESS_KEY", default="")
MEDIA_PROVIDER_WEBHOOK_SECRETS = env.dict("MEDIA_PROVIDER_WEBHOOK_SECRETS", default={})

ENTITLEMENTS_PAYMENTS_SERVICE_TOKEN = env("ENTITLEMENTS_PAYMENTS_SERVICE_TOKEN", default="")
ENTITLEMENTS_RESOURCES_SERVICE_TOKEN = env("ENTITLEMENTS_RESOURCES_SERVICE_TOKEN", default="")
ENTITLEMENTS_MEDIA_SERVICE_TOKEN = env("ENTITLEMENTS_MEDIA_SERVICE_TOKEN", default="")

READER_PLAYER_IDLE_SECONDS = env.int("READER_PLAYER_IDLE_SECONDS", default=1800)
READER_PLAYER_MAX_SESSION_SECONDS = env.int("READER_PLAYER_MAX_SESSION_SECONDS", default=28800)
SHARING_PUBLIC_BASE_URL = env("SHARING_PUBLIC_BASE_URL", default=FRONTEND_BASE_URL)
SHARING_EMBED_BASE_URL = env("SHARING_EMBED_BASE_URL", default="")
SHARING_FALLBACK_IMAGE_URL = env("SHARING_FALLBACK_IMAGE_URL", default="")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structured": {
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s environment=" + ENVIRONMENT,
        }
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "structured"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
