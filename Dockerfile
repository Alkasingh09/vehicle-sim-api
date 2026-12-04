# syntax=docker/dockerfile:1

# Small official Python image. No OS packages are installed: every dependency,
# including the MySQL driver (PyMySQL), is pure Python or ships as a wheel.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Run the app as an unprivileged user instead of root.
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

WORKDIR /app

# Install dependencies first so this layer is cached when only code changes.
# If a local "wheels" folder exists (pre-downloaded packages, see README),
# install from it with no network access; otherwise download from PyPI.
COPY requirements.txt wheel[s] /tmp/build/
RUN if ls /tmp/build/*.whl >/dev/null 2>&1; then \
        pip install --no-index --find-links=/tmp/build -r /tmp/build/requirements.txt; \
    else \
        pip install --retries 10 --timeout 60 -r /tmp/build/requirements.txt; \
    fi \
    && rm -rf /tmp/build

COPY --chown=app:app . .
RUN rm -rf /app/wheels \
    && sed -i "s/\r$//" /app/entrypoint.sh \
    && chmod +x /app/entrypoint.sh \
    && mkdir -p /app/staticfiles \
    && chown app:app /app /app/staticfiles

USER app

EXPOSE 8000

# The container reports healthy only when Django can reach MySQL.
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60", "--access-logfile", "-", "--error-logfile", "-"]
