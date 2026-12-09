FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --create-home --shell /bin/bash appuser

COPY pyproject.toml constraints.txt ./
COPY app ./app

# Código fica com dono root: o appuser só lê e executa.
# Sem pip na imagem final: o da base tem avisos próprios e nada o usa em execução.
RUN pip install --no-cache-dir -c constraints.txt . \
    && rm -rf build agent_api.egg-info \
    && pip uninstall --yes pip

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["uvicorn", "--factory", "app.main:create_asgi_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
