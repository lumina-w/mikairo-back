# syntax=docker/dockerfile:1
# mikairo-back image: one image for api, worker and beat (docker-compose.yml).

FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements/base.txt requirements/base.txt
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install -r requirements/base.txt
COPY . .
# Build-time placeholders only: collectstatic imports the production settings,
# which fail closed without these. None of them is a real value.
RUN DJANGO_SETTINGS_MODULE=config.settings.production \
    SECRET_KEY=build-only APP_NAME=build APP_URL=https://build.invalid \
    DATABASE_URL=postgres://build@localhost/build ALLOWED_HOSTS=build.invalid \
    CSRF_TRUSTED_ORIGINS=https://build.invalid CORS_ALLOWED_ORIGINS=https://build.invalid \
    AUDIT_HASH_KEY=build ADMIN_URL_PATH=build CALENDAR_TOKEN_KEYS=build \
    CATALOG_PRODUCT_SLUG=build CATALOG_DOCS_URL=https://build.invalid \
    /opt/venv/bin/python manage.py collectstatic --noinput

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    DJANGO_SETTINGS_MODULE=config.settings.production \
    EXPORT_STORAGE_PATH=/app/var/exports
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder --chown=app:app /build /app
RUN mkdir -p /app/var/exports && chown -R app:app /app/var
USER app
EXPOSE 8000
# The request carries the first ALLOWED_HOSTS entry as Host: with the
# production settings a bare 127.0.0.1 is a DisallowedHost (400), which kept
# the api unhealthy and made `compose up --wait` in deploy.sh fail.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, sys, urllib.request; host = os.environ.get('ALLOWED_HOSTS', 'localhost').split(',')[0].strip() or 'localhost'; req = urllib.request.Request('http://127.0.0.1:8000/api/v1/health', headers={'Host': host, 'X-Forwarded-Proto': 'https'}); sys.exit(0 if urllib.request.urlopen(req, timeout=3).status == 200 else 1)"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
