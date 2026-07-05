# Backend image — serves all three roles (web, celery worker/Spark driver).
#
# The Celery worker acts as the Spark driver, so it needs a JRE. Rather than
# apt-installing OpenJDK (brittle on Debian slim images / restricted build
# networks), we copy a prebuilt JRE from the official Temurin image. All Python
# deps ship manylinux wheels for 3.11, so no build toolchain is required.

FROM eclipse-temurin:17-jre AS jre

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    JAVA_HOME=/opt/java/openjdk
ENV PATH="${JAVA_HOME}/bin:${PATH}"

# Bring Java in from the Temurin image (no apt needed).
COPY --from=jre /opt/java/openjdk /opt/java/openjdk

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .

# Entrypoint scripts live at repo-root docker/ (build context is the repo root,
# not backend/), so copy them in explicitly. Referenced as docker/entrypoint.*
# from WORKDIR /app in docker-compose.
COPY docker/entrypoint.web.sh docker/entrypoint.worker.sh ./docker/

EXPOSE 8000

# Default command is overridden per-service in docker-compose.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
