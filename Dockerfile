FROM python:3.11-slim

# System deps — mirrors g:/medfloai-Backend/Dockerfile. Playwright needs the
# full chromium runtime; PDF libs are kept for future parity even though
# Phase 1 doesn't use them yet.
RUN apt-get update && apt-get install -y \
    wget curl gnupg build-essential libssl-dev libffi-dev \
    libxml2-dev libxslt1-dev zlib1g-dev libjpeg-dev libpng-dev \
    libpq-dev libpoppler-cpp-dev poppler-utils \
    fonts-liberation libappindicator3-1 libasound2 libatk-bridge2.0-0 \
    libatk1.0-0 libcups2 libdbus-1-3 libdrm2 libgbm1 libgtk-3-0 libnspr4 \
    libnss3 libx11-xcb1 libxcomposite1 libxdamage1 libxrandr2 libxss1 \
    libxtst6 xdg-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps first for better layer caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Playwright chromium — needed for CR Playwright-bootstrap login.
RUN python -m playwright install chromium

# Copy the rest of the project.
COPY . .

# collectstatic is a no-op until we have actual static files, but keep it
# so the image is Cloud-Run shaped when we get there.
RUN python manage.py collectstatic --noinput || true

EXPOSE 8080

# Two default commands — override via docker-compose or Cloud Run:
#   default: ASGI web server on 8080
#   scheduler sidecar: python manage.py run_scheduler
CMD ["gunicorn", "core.asgi:application", \
     "-k", "uvicorn.workers.UvicornWorker", \
     "--bind", "0.0.0.0:8080", \
     "--workers", "3", \
     "--timeout", "1200"]
