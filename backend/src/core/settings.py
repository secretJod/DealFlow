import os
from pathlib import Path
from datetime import timedelta
import dj_database_url  # You need: pip install dj-database-url psycopg2-binary
import cloudinary       # You need: pip install cloudinary django-cloudinary-storage
import cloudinary.uploader
import cloudinary.api
from django.core.exceptions import ImproperlyConfigured


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name, default=''):
    return [v.strip() for v in os.environ.get(name, default).split(',') if v.strip()]

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# --- SECURITY ---
# Secure by default: DEBUG is off unless DJANGO_DEBUG=True (see Docs/environment.md).
DEBUG = env_bool('DJANGO_DEBUG', False)

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            'DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off (production). '
            'For local development set DJANGO_DEBUG=True.'
        )
    SECRET_KEY = 'django-insecure-dev-only-key'

_DEV_HOSTS = ['localhost', '127.0.0.1']
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS') + (_DEV_HOSTS if DEBUG else [])

_DEV_ORIGINS = ['http://localhost:5173', 'http://127.0.0.1:5173',
                'http://localhost:4173', 'http://127.0.0.1:4173']  # Vite dev + preview
# The refresh cookie needs credentialed CORS: only our own site (PUBLIC_ORIGIN) and,
# in DEBUG, the Vite dev server (ADR 0004).
PUBLIC_ORIGIN = os.environ.get('PUBLIC_ORIGIN', '').rstrip('/')
CORS_ALLOWED_ORIGINS = ([PUBLIC_ORIGIN] if PUBLIC_ORIGIN else []) + env_list('CORS_ALLOWED_ORIGINS') + (_DEV_ORIGINS if DEBUG else [])
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

# Google Sign-In: the OAuth client id is public (ID-token flow, no client secret).
GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# --- APPLICATION DEFINITION ---
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'cloudinary_storage',  # Must be above staticfiles
    'django.contrib.staticfiles',
    'django.contrib.postgres',   # pgvector HnswIndex (issue #16)
    'cloudinary',          # Cloudinary support
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',  # refresh rotation + logout (ADR 0004)
    'corsheaders',
    'src.listings',            # Corrected from 'src.listings' for standard structure
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # For static files in prod
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

ROOT_URLCONF = 'src.core.urls' # Changed from 'src.core.urls'
WSGI_APPLICATION = 'src.core.wsgi.application'

# --- DATABASE (Neon & Local Postgres) ---
# Uses Neon URL if DATABASE_URL exists (Production), else local Postgres (Development)
DATABASES = {
    'default': dj_database_url.config(
        default='postgres://karanupadhyay:@localhost:5432/dealflow_db',
        conn_max_age=600,
        conn_health_checks=True,
    )
}

# --- MEDIA & CLOUDINARY STORAGE ---
# Keeps your 35 product images alive forever on the cloud
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUDINARY_CLOUD_NAME'),
    'API_KEY': os.environ.get('CLOUDINARY_API_KEY'),
    'API_SECRET': os.environ.get('CLOUDINARY_API_SECRET'),
}

DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# --- STATIC FILES (WhiteNoise) ---
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# --- REST & AUTH ---
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    )
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# These tell Django to use Cloudinary instead of your local folder
DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'