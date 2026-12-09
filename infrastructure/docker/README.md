# Docker deployment notes

The root `Dockerfile` builds the Django/Gunicorn image. `docker-compose.yml` provides PostgreSQL, Redis, the web application, a Celery worker and Celery beat for local or review environments.

Production deployments must supply real secrets through the orchestrator secret mechanism, use HTTPS termination, set `DJANGO_SECRET_KEY`, restrict `DJANGO_ALLOWED_HOSTS`, and replace all example passwords.
