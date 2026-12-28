FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends gosu \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && addgroup --system dwp \
    && adduser --system --ingroup dwp dwp
COPY . .
RUN mkdir -p /app/private_media /app/staticfiles \
    && chown -R dwp:dwp /app
ENV PORT=8000 WEB_CONCURRENCY=3
USER dwp
RUN DJANGO_DEBUG=1 DJANGO_SECRET_KEY=build-only-not-a-runtime-secret python manage.py collectstatic --noinput
USER root
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
EXPOSE 8000
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-3} --access-logfile - --error-logfile - --timeout 60"]

