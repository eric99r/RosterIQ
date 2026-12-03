FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
RUN --mount=type=secret,id=custom_ca --mount=type=cache,target=/root/.cache/pip \
    if [ -f /run/secrets/custom_ca ]; then export PIP_CERT=/run/secrets/custom_ca; fi; \
    pip install . && useradd --create-home appuser && \
    mkdir -p /home/appuser/.cache/rosteriq && chown -R appuser:appuser /home/appuser/.cache
COPY alembic.ini ./
COPY migrations ./migrations

FROM base AS checks
RUN --mount=type=secret,id=custom_ca --mount=type=cache,target=/root/.cache/pip \
    if [ -f /run/secrets/custom_ca ]; then export PIP_CERT=/run/secrets/custom_ca; fi; \
    pip install '.[dev]'
COPY tests ./tests
COPY scripts ./scripts
USER appuser
CMD ["python", "scripts/check.py"]

FROM base AS runtime
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
