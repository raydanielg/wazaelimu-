# Module 01 — Operations Guide

## Required services

- PostgreSQL 16 or a compatible supported PostgreSQL version;
- Redis 7 or a compatible supported Redis version;
- Python 3.12;
- Celery worker and Celery beat for asynchronous operational tasks.

## Local setup

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements/development.txt
cp .env.example .env
python manage.py migrate
python manage.py bootstrap_core
python manage.py verify_core
python manage.py runserver
```

Set `DATABASE_URL` and `REDIS_URL` for the local services before migration.

The local development machine used for verification runs PostgreSQL 16 on port 5433 and Redis on port 6379. Port 5432 may be occupied by another PostgreSQL installation, so always confirm the actual listener before configuring `DATABASE_URL`.

## Environment variables

Use `.env.example` as the template. Required production values include:

- `DJANGO_SECRET_KEY`
- `DJANGO_SETTINGS_MODULE=config.settings.production`
- `DJANGO_ALLOWED_HOSTS`
- `DATABASE_URL`
- `REDIS_URL`
- `CELERY_BROKER_URL`
- `CELERY_RESULT_BACKEND`
- `CORS_ALLOWED_ORIGINS`
- `CSRF_TRUSTED_ORIGINS`
- `APP_VERSION`
- `BUILD_ID`
- `ENVIRONMENT`

Never commit `.env` or real secrets. Editable platform settings must contain secret references, not secret values.

## Bootstrap

Run:

```bash
python manage.py bootstrap_core
```

The command is idempotent. It:

- verifies database connectivity;
- creates protected settings categories;
- registers initial settings only when missing;
- registers Module 01 as installed/operational;
- reserves future module metadata without marking it operational;
- registers initial policies and feature flags;
- preserves existing administrator-modified values;
- checks for circular dependencies.

It does not reset production configuration.

## Verification

Run:

```bash
python manage.py verify_core
```

The command verifies database connectivity, core tables, required settings, Redis cache functionality, module dependency integrity, maintenance service availability and configuration status. It exits nonzero on failure, making it suitable for deployment checks.

## Export and import

Export non-sensitive configuration:

```bash
python manage.py export_core_config core-config.json
```

Import missing records without overwriting existing records:

```bash
python manage.py import_core_config core-config.json
```

Sensitive values are redacted in exports. Imports are additive/skip-existing and are not a replacement for reviewed migrations.

## Running application processes

Development:

```bash
python manage.py runserver
```

Production-style web process:

```bash
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60
```

Celery worker:

```bash
celery -A config.celery:app worker --loglevel=INFO
```

Celery beat:

```bash
celery -A config.celery:app beat --loglevel=INFO
```

## Docker Compose

A root `Dockerfile` and `docker-compose.yml` are provided. Compose services include PostgreSQL, Redis, backend, Celery worker and Celery beat.

Example passwords in Compose are local placeholders only. Production deployments must inject secrets through the orchestrator and must not use committed passwords.

An example Nginx virtual host is available at `infrastructure/nginx/waza-elimu.conf.example`.

## Health checks

Public/operational probes:

- `GET /api/v1/core/health/live/`
- `GET /api/v1/core/health/ready/`

Privileged diagnostics:

- `GET /api/v1/core/admin/health/`
- `GET /api/v1/core/admin/configuration/status/`

Public endpoints avoid internal infrastructure disclosure. Privileged endpoints require `core.view_operational_health`.

## Maintenance operations

1. Create a scheduled or emergency window through the admin API or Django Admin.
2. Include public-safe messaging and affected scopes.
3. Add explicit `allowed_route_prefixes` only for routes that must remain operational.
4. Activate the window manually or allow the due-maintenance Celery task to activate it.
5. Health and public maintenance endpoints remain accessible.
6. Authorized operational users may bypass after server-side authentication.
7. Deactivate the window when work completes.
8. Expired windows are marked expired by the periodic task.

## Backup and restore

PostgreSQL backups are mandatory because PostgreSQL is the source of truth for configuration, revisions, policies, module registry and maintenance history. Redis data is disposable and does not require durable backup.

Before restoring configuration tables, verify migration compatibility and run `verify_core` after restore.

## Observability

Logs are structured with timestamp, level, logger name, message and environment. Requests carry correlation IDs. Monitor:

- API latency and error rate;
- PostgreSQL connectivity;
- Redis connectivity;
- cache health;
- Celery worker/beat health;
- failed configuration updates;
- active/expired maintenance state;
- dependency validation failures.

Never log secrets, raw sensitive settings, tokens or passwords.

## Verification commands used during implementation

```bash
python manage.py check
python manage.py migrate
python manage.py bootstrap_core
python manage.py bootstrap_core   # repeated to verify idempotency
python manage.py verify_core
python manage.py spectacular --file /tmp/waza-schema.yml --validate
pytest apps/core/tests --disable-warnings
ruff check apps config
```

## Incident considerations

- If Redis is unavailable, configuration reads fall back to PostgreSQL but performance may degrade.
- If maintenance appears stuck, inspect `MaintenanceWindow` rows and run the expiry task or deactivate the active window as an authorized operator.
- If bootstrap detects missing dependencies or circular module references, do not force-enable dependent modules; repair registry metadata first.
