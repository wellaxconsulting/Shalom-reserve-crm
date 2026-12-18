FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    APP_HOST=0.0.0.0 \
    PORT=8090 \
    DATA_DIR=/var/data

WORKDIR /app

COPY . /app
RUN mkdir -p /var/data/uploads

EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8090\")}/api/health', timeout=3)" || exit 1

CMD ["python3", "app.py"]
