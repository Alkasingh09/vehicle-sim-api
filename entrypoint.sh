#!/bin/sh
# Container start-up: wait for MySQL, apply migrations, collect static files,
# then hand over to the main process (Gunicorn by default).
set -eu

if [ "${DB_ENGINE:-mysql}" = "mysql" ]; then
    echo "Waiting for MySQL at ${DB_HOST:-db}:${DB_PORT:-3306}..."
    retries=30
    until python - <<'PY'
import os, sys
import MySQLdb
try:
    MySQLdb.connect(
        host=os.environ.get("DB_HOST", "db"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("MYSQL_USER", ""),
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=os.environ.get("MYSQL_DATABASE", ""),
    ).close()
except Exception:
    sys.exit(1)
PY
    do
        retries=$((retries - 1))
        if [ "$retries" -le 0 ]; then
            echo "MySQL did not become available in time." >&2
            exit 1
        fi
        sleep 2
    done
    echo "MySQL is up."
fi

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    python manage.py migrate --noinput
fi

python manage.py collectstatic --noinput --verbosity 0

exec "$@"
