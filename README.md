# Waza Elimu Backend

Django 5.2 modular-monolith backend for Waza Elimu. Module 01 provides the Core System & Platform Management foundation: platform settings, versioned configuration, feature flags, module registry, policies, maintenance mode, operational health and configuration audit events.

## Technology

- Python 3.12
- Django 5.2 LTS
- Django REST Framework
- PostgreSQL
- Redis
- Celery
- drf-spectacular
- pytest, Factory Boy, Ruff

## Project layout

- `config/` — Django settings, URLs, ASGI/WSGI and Celery configuration
- `apps/core/` — Module 01 implementation
- `apps/identity/` — minimal migration-safe custom user foundation only
- `apps/access_control/` — reserved namespace for Module 03
- `apps/common/` — shared API responses, pagination and exceptions
- `requirements/` — pinned dependency sets
- `docs/` — architecture, database, API, security and operations documentation
- `infrastructure/` — Docker and Nginx deployment examples

## Local installation

Install and start PostgreSQL and Redis first. Then:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements/development.txt
cp .env.example .env
```

Edit `.env` for the actual local PostgreSQL listener. On the machine used for implementation, PostgreSQL 16 listens on port 5433 while another PostgreSQL installation occupies port 5432.

Example local value:

```env
DATABASE_URL=postgres://group@127.0.0.1:5433/waza_elimu
REDIS_URL=redis://127.0.0.1:6379/0
```

Create the database if needed, then run:

```bash
python manage.py migrate
python manage.py bootstrap_core
python manage.py verify_core
python manage.py runserver
```

## API documentation

After starting the server:

- OpenAPI schema: `http://127.0.0.1:8000/api/schema/`
- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- ReDoc: `http://127.0.0.1:8000/api/redoc/`

Core APIs are under `/api/v1/core/`.

## Verification

```bash
python manage.py check
python manage.py verify_core
python manage.py spectacular --file /tmp/waza-schema.yml --validate
pytest apps/core/tests --disable-warnings
ruff check apps config
```

## Background workers

```bash
celery -A config.celery:app worker --loglevel=INFO
celery -A config.celery:app beat --loglevel=INFO
```

## Docker

`Dockerfile` and `docker-compose.yml` are provided. Docker was not available on the implementation machine, so the files are reviewed deployment configuration but have not been locally image-built. Do not use example Compose passwords in production.

## Documentation index

- `docs/architecture/module-01-core-architecture.md`
- `docs/database/module-01-data-model.md`
- `docs/api/module-01-api-reference.md`
- `docs/security/module-01-security.md`
- `docs/operations/module-01-operations.md`
- `docs/modules/module-01-dependencies.md`
- `docs/modules/module-01-acceptance-criteria.md`

## Scope boundary

This repository state implements Module 01 only. It does not implement authentication workflows, RBAC business logic, education, marketplace, payments, finance or content management modules.
