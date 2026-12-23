from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="dev-insecure-change-me")
DEBUG = env.bool("DEBUG", default=True)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["*"])

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.postgres",
    "rest_framework",
    "core",
    "merchants",
    "enrichment",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# DATABASE_URL wins. In AWS the ECS task gets the parts as separate secrets, so assemble it.
if "DATABASE_URL" not in env.ENVIRON and env("DB_HOST", default=None):
    from core.db_url import build as _build_db_url

    env.ENVIRON["DATABASE_URL"] = _build_db_url(
        host=env("DB_HOST"),
        port=env("DB_PORT", default=None),
        name=env("DB_NAME", default="merchantmatch"),
        user=env("DB_USER"),
        password=env("DB_PASSWORD"),
    )
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres://merchantmatch:merchantmatch@localhost:5432/merchantmatch",
    )
}
# Reuse connections across requests: each new connection also pays the pg_trgm
# set_config round trip in enrichment/apps.py.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

# No Django static files of our own (no admin, JSON-only API), so no STATIC_ROOT.
STATIC_URL = "static/"

# The built dashboard (dashboard/dist) is copied here by the Dockerfile. WhiteNoise serves
# its assets at the site root; core.views.SpaView serves index.html for client-side routes.
DASHBOARD_DIST = Path(env("DASHBOARD_DIST", default=str(BASE_DIR / "dashboard_dist")))
WHITENOISE_ROOT = DASHBOARD_DIST if DASHBOARD_DIST.is_dir() else None
WHITENOISE_INDEX_FILE = True
WHITENOISE_MAX_AGE = 60 * 60 * 24 * 7

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.authentication.ApiKeyAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["core.permissions.HasApiKey"],
    "UNAUTHENTICATED_USER": None,
}

# Matching. The similarity threshold drives the pg_trgm `%` operator (and so
# the GIN index); the accept threshold is the floor for calling a fuzzy hit a match.
MATCH_SIMILARITY_THRESHOLD = env.float("MATCH_SIMILARITY_THRESHOLD", default=0.3)
MATCH_ACCEPT_THRESHOLD = env.float("MATCH_ACCEPT_THRESHOLD", default=0.45)
