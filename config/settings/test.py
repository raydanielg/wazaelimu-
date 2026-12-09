from .base import *  # noqa: F401,F403

DEBUG = False
ENVIRONMENT = "testing"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
DATABASES["default"] = env.db_url("TEST_DATABASE_URL", default="postgres:///waza_elimu_test")  # noqa: F405
CACHES["default"]["LOCATION"] = env("TEST_REDIS_URL", default="redis://127.0.0.1:6379/9")  # noqa: F405
CELERY_TASK_ALWAYS_EAGER = True

IDENTITY_OTP_CONSOLE_DELIVERY = True
IDENTITY_EXPOSE_DEVELOPMENT_OTP = True

MEDIA_SCANNER_PROVIDER = "development_eicar"
MEDIA_STORAGE_PROVIDER = "local"
