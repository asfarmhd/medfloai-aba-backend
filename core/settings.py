"""
Django settings for medfloai-aba-backend.

Mirrors the conventions of g:/medfloai-Backend/core/settings.py so engineers
familiar with the main backend can navigate this project immediately.

Environment:
    All configuration is driven by env vars (see .env.example). A `.env` file
    is loaded automatically for local development via python-dotenv.

    PRODUCTION=true|false  toggles production vs local-dev behaviour.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


# =============================================================================
# PATHS + ENV LOADING
# =============================================================================

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

PRODUCTION = os.environ.get('PRODUCTION', 'false').lower() == 'true'


# =============================================================================
# SECURITY / CORE
# =============================================================================

SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-dev-key-replace-in-production-0123456789abcdefghijklmn',
)

DEBUG = not PRODUCTION

ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', '*').split(',') if h.strip()]


# =============================================================================
# INSTALLED APPS
# =============================================================================

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # 3rd-party
    'corsheaders',
    'rest_framework',

    # Project apps
    'accounts',
    'clinics',
    'centralreach',
]

AUTH_USER_MODEL = 'accounts.User'


# =============================================================================
# MIDDLEWARE
# =============================================================================

MIDDLEWARE = [
    'django.middleware.gzip.GZipMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'
ASGI_APPLICATION = 'core.asgi.application'


# =============================================================================
# DATABASE (PostgreSQL, always — dev and prod)
# =============================================================================

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'medfloai-aba'),
        'USER': os.environ.get('DB_USER', 'postgres'),
        'PASSWORD': os.environ.get('DB_PASSWORD', 'postgres'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        # Uses the Postgres you already run on your host — same pattern as
        # g:/medfloai-Backend. Override via env for prod (e.g., Cloud SQL).
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}


# =============================================================================
# AUTH / PASSWORD VALIDATION
# =============================================================================

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# =============================================================================
# DRF
# =============================================================================

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_PARSER_CLASSES': ['rest_framework.parsers.JSONParser'],
    # Auth is enforced per-view via the @verify_token decorator, mirroring the
    # main backend. We intentionally do NOT configure DEFAULT_AUTHENTICATION_CLASSES
    # so views stay explicit.
    'DEFAULT_AUTHENTICATION_CLASSES': [],
    'DEFAULT_PERMISSION_CLASSES': [],
}


# =============================================================================
# CORS
# =============================================================================

if PRODUCTION:
    CORS_ALLOWED_ORIGINS = [
        o.strip() for o in os.environ.get('CORS_ALLOWED_ORIGINS', '').split(',') if o.strip()
    ]
else:
    CORS_ALLOW_ALL_ORIGINS = True

CORS_ALLOW_CREDENTIALS = True


# =============================================================================
# I18N / TZ
# =============================================================================

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True


# =============================================================================
# STATIC / MEDIA (local Phase 1 — GCS adapter arrives in Phase 2)
# =============================================================================

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DATA_UPLOAD_MAX_MEMORY_SIZE = 100 * 1024 * 1024  # 100 MB
FILE_UPLOAD_MAX_MEMORY_SIZE = 100 * 1024 * 1024

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# =============================================================================
# LOGGING (mirrors main backend)
# =============================================================================

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'json': {
            '()': 'pythonjsonlogger.json.JsonFormatter',
            'format': '%(asctime)s %(levelname)s %(name)s %(message)s',
        },
    },
    'handlers': {
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'json_console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'json',
        },
    },
    'root': {'handlers': ['console'], 'level': 'INFO'},
    'loggers': {
        'django': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'django.request': {'handlers': ['console'], 'level': 'DEBUG', 'propagate': False},
        'django.server': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'django.db.backends': {'level': 'WARNING', 'propagate': True},
        # Security / audit logger — JSON-formatted for structured log aggregation.
        'security': {'handlers': ['json_console'], 'level': 'INFO', 'propagate': False},
    },
}


# =============================================================================
# PROJECT-SPECIFIC CONFIG
# =============================================================================

FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5173')

# Firebase credentials file path (set up in Step 3; see .env.example).
FIREBASE_CREDENTIALS_PATH = os.environ.get(
    'FIREBASE_CREDENTIALS_PATH',
    str(BASE_DIR / 'medfloai-aba-firebase-adminsdk.json'),
)

# CentralReach credential encryption key (Fernet — generate via:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# ). Required for Step 6+.
CR_ENCRYPTION_KEY = os.environ.get('CR_ENCRYPTION_KEY', '')

# Session storage adapter — "local" (filesystem) in Phase 1, "gcs" in Phase 2.
SESSION_STORAGE_BACKEND = os.environ.get('SESSION_STORAGE_BACKEND', 'local')

# How long a captured CentralReach storage_state is considered valid before we
# force a Playwright re-login. Conservative default; can extend once we observe
# real session lifetimes in production.
CR_SESSION_TTL_DAYS = int(os.environ.get('CR_SESSION_TTL_DAYS', '7'))

# How often the run_scheduler loop wakes up to check for due syncs (seconds).
SCHEDULER_TICK_SECONDS = int(os.environ.get('SCHEDULER_TICK_SECONDS', '60'))
