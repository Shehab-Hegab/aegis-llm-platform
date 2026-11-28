FROM python:3.11-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY aegis ./aegis
RUN pip install --no-cache-dir .
COPY policies ./policies
COPY config ./config
COPY evidence ./evidence
RUN useradd --create-home --shell /bin/bash aegis && chown -R aegis:aegis /app
USER aegis
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1
CMD ["uvicorn", "aegis.api.app:app", "--host", "0.0.0.0", "--port", "8000"]