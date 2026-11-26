from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-mb+xh0ffhie0kqla(tw47bo%qc2@g978i6u1(x$b2d_4-c)%*w",
)

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "rest_framework_simplejwt",
    "django_filters",
    "drf_spectacular",
    "comun",
    "biblioteca",
    "tienda",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "aguilar_semana13.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

WSGI_APPLICATION = "aguilar_semana13.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- Django REST Framework
# Las tasas de throttling siguen el enunciado (10 por hora / minuto) y pueden
# ajustarse por variables de entorno sin tocar el código.
def _tasa(nombre, defecto):
    return os.environ.get(f"THROTTLE_{nombre.upper()}", defecto)


REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "comun.authentication.ExpiringTokenAuthentication",  # Token (DRF) con expiración
        "rest_framework_simplejwt.authentication.JWTAuthentication",  # JWT opcional (apps móviles)
        "rest_framework.authentication.SessionAuthentication",  # admin web / Browsable API (con CSRF)
        "rest_framework.authentication.BasicAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_PAGINATION_CLASS": "comun.pagination.PaginacionCasos",
    "PAGE_SIZE": 10,  # máximo 10 ítems por página
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "comun.throttling.AnonLogThrottle",
        "comun.throttling.UserLogThrottle",
        "comun.throttling.BurstRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": _tasa("anon", "10/hour"),
        "user": _tasa("user", "10/hour"),
        "burst": _tasa("burst", "10/minute"),
        "checkout": _tasa("checkout", "10/hour"),
        "search": _tasa("search", "10/hour"),
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

# Hash rápido solo al correr los tests (acelera la suite)
import sys  # noqa: E402

if "test" in sys.argv:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

TOKEN_EXPIRATION_HOURS = int(os.environ.get("TOKEN_EXPIRATION_HOURS", "24"))

from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ---------------------------------------------------------------- CORS / CSRF
CORS_ALLOWED_ORIGINS = [
    # Caso 1 - Biblioteca UNCP
    "https://campus.uncp.edu.pe",
    "https://app-movil.uncp.edu.pe",
    # Caso 2 - TecnoMarket Perú
    "https://tecnomarket.pe",
    "https://app.tecnomarket.pe",
    "https://admin.tecnomarket.pe",
    # Desarrollo local (SPA)
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/.*$"

# CSRF: las peticiones con Token/JWT quedan exentas (DRF solo aplica CSRF a SessionAuthentication);
# el admin web y la Browsable API mantienen la protección CSRF.
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SAMESITE = "Lax"

# ---------------------------------------------------------------- HTTPS obligatorio en producción
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

# ---------------------------------------------------------------- Logs (auditoría y throttling)
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{asctime} {levelname} {name} {message}", "style": "{"}},
    "handlers": {
        "auditoria": {"class": "logging.FileHandler", "filename": LOG_DIR / "auditoria.log", "formatter": "simple", "encoding": "utf-8"},
        "throttling": {"class": "logging.FileHandler", "filename": LOG_DIR / "throttling.log", "formatter": "simple", "encoding": "utf-8"},
    },
    "loggers": {
        "api.auditoria": {"handlers": ["auditoria"], "level": "INFO", "propagate": False},
        "api.throttling": {"handlers": ["throttling"], "level": "WARNING", "propagate": False},
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "API Semana 13 · Biblioteca UNCP + TecnoMarket Perú",
    "DESCRIPTION": (
        "**Caso 1** – API de la Biblioteca Central UNCP (libros, revistas, préstamos, usuarios).\n\n"
        "**Caso 2** – API de e-commerce TecnoMarket Perú (productos, carrito, órdenes, reseñas).\n\n"
        "Autenticación: `POST /api/auth/token/` y luego header `Authorization: Token <clave>` "
        "(o JWT `Authorization: Bearer <access>` vía `/api/auth/jwt/`)."
    ),
    "VERSION": "2.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_SETTINGS": {
        "deepLinking": True,
        "persistAuthorization": True,
        "filter": True,  # caja de búsqueda por tag: escriba "Caso 1" o "Caso 2"
        "docExpansion": "list",
        "queryConfigEnabled": DEBUG,  # solo en desarrollo: /api/docs/?filter=Caso%201
    },
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/",
    "ENUM_NAME_OVERRIDES": {
        "CategoriaBibliotecaEnum": "biblioteca.models.Categoria",
        "EstadoPrestamoEnum": "biblioteca.models.Prestamo.Estado",
        "EstadoAdquisicionEnum": "biblioteca.models.SolicitudAdquisicion.Estado",
        "EstadoOrdenEnum": "tienda.models.Orden.Estado",
    },
}
