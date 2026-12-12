# Multi-arch Python 3.12 slim image (works natively on Raspberry Pi 4/5 ARM64 & x86_64)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=3000 \
    DATA_DIR=/app/data

WORKDIR /app

# Install minimal runtime deps (tzdata for accurate local dayparting on Pi)
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY server /app/server
COPY static /app/static

RUN mkdir -p /app/data/photos \
    && useradd -m -u 1000 dashboard \
    && chown -R dashboard:dashboard /app

USER dashboard

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/api/health', timeout=3)"

CMD ["uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "3000"]
