FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv/dataforge
COPY requirements.txt .
RUN --mount=type=secret,id=pip_ca,target=/etc/ssl/certs/ca-certificates.crt \
    pip install --cert /etc/ssl/certs/ca-certificates.crt --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic.ini .
COPY migrations ./migrations
RUN mkdir -p /var/lib/celery \
    && chown -R 10001:10001 /var/lib/celery \
    && chmod -R a+rX /srv/dataforge

USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
