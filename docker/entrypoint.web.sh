#!/usr/bin/env bash
set -euo pipefail

# Migrations are applied by the one-shot `migrate` service before this starts.
python manage.py collectstatic --noinput || true

exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 120
