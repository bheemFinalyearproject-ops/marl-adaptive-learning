#!/bin/sh
set -e

if [ "$DB_ENGINE" = "mysql" ]; then
  echo "Waiting for MySQL at ${DB_HOST:-db}:${DB_PORT:-3306}..."
  python - <<'PY'
import os, socket, time
host = os.environ.get("DB_HOST", "db")
port = int(os.environ.get("DB_PORT", "3306"))
for attempt in range(30):
    try:
        with socket.create_connection((host, port), timeout=2):
            print("MySQL is reachable!")
            break
    except OSError:
        time.sleep(2)
else:
    raise SystemExit("MySQL did not become ready in time.")
PY
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput
python manage.py seed_marl

exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:${PORT:-8000} \
  --workers ${WEB_CONCURRENCY:-3} \
  --timeout 120 \
  --access-logfile -
