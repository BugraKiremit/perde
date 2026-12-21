FROM python:3.13-slim AS build
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /venv && /venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.13-slim
ARG APP_VERSION=dev
ARG GIT_COMMIT=local
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=production APP_VERSION=$APP_VERSION GIT_COMMIT=$GIT_COMMIT \
    DATABASE_URL=sqlite:////data/perde.db PORT=8000
RUN useradd --uid 10001 --create-home perde && mkdir /data && chown perde /data
COPY --from=build /venv /venv
WORKDIR /srv
COPY app ./app
LABEL org.opencontainers.image.source=https://github.com/BugraKiremit/perde
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/readyz', timeout=2)"
CMD ["sh", "-c", "exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*' --no-access-log"]
