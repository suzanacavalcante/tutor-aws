FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --create-home --shell /bin/bash appuser

COPY pyproject.toml ./
COPY app ./app
COPY seed ./seed

# Código fica com dono root: o appuser só lê e executa.
RUN pip install --no-cache-dir .

USER appuser

EXPOSE 8001

CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
