"""
Configuración de Hostal Terra (Django 5.x).

Toda la configuración sensible viene de variables de entorno (python-decouple),
de modo que el mismo código corre en desarrollo (SQLite) y en PaaS (PostgreSQL).
"""
import base64
import hashlib
import os
from pathlib import Path

import dj_database_url
from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Núcleo y seguridad
# ---------------------------------------------------------------------------
DEBUG = config("DEBUG", default=False, cast=bool)

SECRET_KEY = config("SECRET_KEY", default="")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise ImproperlyConfigured("Defina SECRET_KEY en las variables de entorno.")

ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", default="", cast=Csv())

# Hostnames públicos que inyectan Render / Railway automáticamente.
for _var in ("RENDER_EXTERNAL_HOSTNAME", "RAILWAY_PUBLIC_DOMAIN"):
    _host = config(_var, default="")
    if _host:
        ALLOWED_HOSTS.append(_host)
        CSRF_TRUSTED_ORIGINS.append(f"https://{_host}")

# Clave AES-256 (32 bytes, base64 urlsafe) para cifrar documentos de identidad.
FIELD_ENCRYPTION_KEY = config("FIELD_ENCRYPTION_KEY", default="")
if not FIELD_ENCRYPTION_KEY:
    if DEBUG:
        FIELD_ENCRYPTION_KEY = base64.urlsafe_b64encode(
            hashlib.sha256(SECRET_KEY.encode()).digest()
        ).decode()
    else:
        raise ImproperlyConfigured("Defina FIELD_ENCRYPTION_KEY (32 bytes en base64 urlsafe).")

# ---------------------------------------------------------------------------
# Aplicaciones y middleware
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "gestion.apps.GestionConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "gestion.middleware.content_security_policy",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # estáticos en PaaS
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # protección CSRF (OWASP)
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Base de datos: PostgreSQL vía DATABASE_URL; SQLite solo como respaldo local.
# ---------------------------------------------------------------------------
_sqlite_url = f"sqlite:///{(BASE_DIR / 'db.sqlite3').as_posix()}"
DATABASES = {
    "default": dj_database_url.parse(
        config("DATABASE_URL", default="") or _sqlite_url,
        conn_max_age=600,
        conn_health_checks=True,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Autenticación y sesiones
# ---------------------------------------------------------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",  # Argon2id
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "app"
LOGOUT_REDIRECT_URL = "login"

SESSION_COOKIE_AGE = 60 * 60 * 8  # una jornada
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# ---------------------------------------------------------------------------
# Internacionalización
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Punta_Arenas"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Archivos estáticos (WhiteNoise). No hay MEDIA: el modelo no usa FileField/ImageField.
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [d for d in [BASE_DIR / "static"] if d.exists()]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}
WHITENOISE_MANIFEST_STRICT = False

# ---------------------------------------------------------------------------
# Endurecimiento para producción (DEBUG=False)
# ---------------------------------------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # proxy PaaS
    SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# ---------------------------------------------------------------------------
# Django REST Framework (la API que consume React)
# Misma sesión que las vistas de Django: cookie HttpOnly + token CSRF.
# ---------------------------------------------------------------------------
# Proxies de confianza delante de la app (Render = 1). Se usa para obtener la IP real
# del cliente en el límite de intentos de login y en el limitador de la API.
NUM_PROXIES = config("NUM_PROXIES", default=0, cast=int)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["gestion.permissions.EsPersonal"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "600/hour",
        "user": "3000/hour",
        "portal": "30/minute",   # portal del huésped (enlace firmado)
        "publico": "120/minute",        # sitio web: catálogo y disponibilidad (solo lectura)
        "publico_fotos": "600/minute",  # sitio web: imágenes (cada página carga varias)
        "publico_reserva": "10/hour",   # sitio web: solicitudes de reserva (evita bloquear fechas con spam)
        "webhook": "120/minute",  # avisos de Booking.com
        "tareas": "10/hour",      # tareas diarias (automatización)
    },
    "NUM_PROXIES": NUM_PROXIES or None,
    "EXCEPTION_HANDLER": "gestion.api.manejador_excepciones",
}

# Caché en la base de datos: compartida por todos los procesos de gunicorn, sin Redis.
# Requiere una vez: python manage.py createcachetable
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "cache_hostal",
    }
}

# Límite de intentos de login (RNF-SEG-01): bloqueo de 15 minutos tras 5 fallos.
LOGIN_MAX_INTENTOS = 5
LOGIN_BLOQUEO_SEGUNDOS = 15 * 60

# Registro público de personal: máximo de solicitudes por IP en la ventana indicada.
REGISTRO_MAX_POR_IP = 5
REGISTRO_VENTANA_SEGUNDOS = 60 * 60

# ---------------------------------------------------------------------------
# Parámetros propios de Hostal Terra
# ---------------------------------------------------------------------------
# Retención de datos personales: 1 año desde el check-out (Ley N° 21.719).
HUESPED_RETENCION_DIAS = config("HUESPED_RETENCION_DIAS", default=365, cast=int)
# Tamaño máximo por escaneo, firma o foto (RNF-SEG-08).
ARCHIVO_MAX_BYTES = config("ARCHIVO_MAX_MB", default=5, cast=int) * 1024 * 1024
# Secreto compartido para la firma HMAC del webhook de Booking.com (RNF-SEG-09).
BOOKING_WEBHOOK_SECRET = config("BOOKING_WEBHOOK_SECRET", default="")
# Token de la automatización que dispara las tareas diarias. Vacío = el endpoint queda desactivado.
TAREAS_TOKEN = config("TAREAS_TOKEN", default="")
BOOKING_API_BASE_URL = config("BOOKING_API_BASE_URL", default="https://mock.booking.local/api")
BOOKING_API_MOCK_FORZAR_ERROR = config("BOOKING_API_MOCK_FORZAR_ERROR", default=False, cast=bool)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"gestion": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}

PASARELA_ONLINE = "SIMULADA"          # "WEBPAY_PLUS" para usar Transbank
CAJA_OBLIGATORIA = False              # True exige caja abierta para cobrar efectivo
TBK_AMBIENTE = "integracion"          # "produccion" cuando el cliente tenga contrato
TBK_COMMERCE_CODE = ""                # obligatorios solo en producción
TBK_API_KEY = ""

PORTAL_BASE_URL = config("PORTAL_BASE_URL", default="http://127.0.0.1:8000" if DEBUG else "")
CHECKIN_DIAS_ANTICIPACION = config("CHECKIN_DIAS_ANTICIPACION", default=3, cast=int)  # días antes de la llegada
CHECKIN_FIRMA_EN_PORTAL = config("CHECKIN_FIRMA_EN_PORTAL", default=False, cast=bool)  # False: firma en recepción
NOMBRE_ESTABLECIMIENTO = config("NOMBRE_ESTABLECIMIENTO", default="Hostal Terra")
# Aparece en el consentimiento informado: a dónde escribir para ejercer los derechos sobre los datos personales.
CONTACTO_PRIVACIDAD = config("CONTACTO_PRIVACIDAD", default="") or "la recepción del establecimiento"
EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = config("EMAIL_HOST", default="localhost")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="Hostal Terra <no-responder@localhost>")
# Vistas de prueba de códigos HTTP (/api/pruebas/): apagadas salvo que el entorno las active (OWASP A02).
HABILITAR_VISTAS_PRUEBA = config("HABILITAR_VISTAS_PRUEBA", default=False, cast=bool)