"""
Django settings for Kisii University Library Management System API (COMP 330).

Covers all 9 Backend Functional Architectures:
1. Contract-Driven API Gateway & Request/Response (DRF + drf-spectacular)
2. Authentication & Authorization (SimpleJWT, OAuth2, API Keys, RBAC)
3. Core Library Domain (Catalog, Members, Circulation)
4. Database Integration & Persistence (Django ORM, Indexes, Atomic Transactions)
5. Payments Integration (M-Pesa Daraja STK Push & Webhooks)
6. External & Mocked Integrations (ISBN Lookup & Student Registry Adapter)
7. AI Features (Recommendations, Smart Search, Forecasting, Auto-Categorize, Chat)
8. Notifications (Email & SMS Gateway + Delivery Logs)
9. Background Jobs, Observability & Deployment (Celery, Structured Logging, Docker)
"""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-comp330-kisii-library-dev-secret-key-change-in-prod",
)
DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() in ("true", "1", "yes")
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver,*").split(",")
    if h.strip()
]

# Application definition
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party apps
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    # Local domain apps (registered step-by-step)
    "apps.common",
    "apps.accounts",
    "apps.catalog",
    "apps.members",
    "apps.circulation",
    "apps.payments",
    "apps.integrations",
    "apps.notifications",
    "apps.ai_features",
    "apps.jobs",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "apps.common.middleware.RequestContextLoggingMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "library_backend.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "library_backend.wsgi.application"
ASGI_APPLICATION = "library_backend.asgi.application"

# Database (Supports MySQL Workbench via DB_ENGINE=mysql or DATABASE_URL, with SQLite fallback)
DATABASE_URL = os.environ.get("DATABASE_URL")
DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite").strip().lower()

if DATABASE_URL:
    db_config = dj_database_url.parse(DATABASE_URL, conn_max_age=600)
    if "mysql" in db_config.get("ENGINE", ""):
        db_config.setdefault("OPTIONS", {})
        db_config["OPTIONS"].setdefault("charset", "utf8mb4")
        db_config["OPTIONS"].setdefault("init_command", "SET sql_mode='STRICT_TRANS_TABLES'")
    DATABASES = {"default": db_config}
elif DB_ENGINE == "mysql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("MYSQL_DATABASE", "kisii_library_db"),
            "USER": os.environ.get("MYSQL_USER", "root"),
            "PASSWORD": os.environ.get("MYSQL_PASSWORD", ""),
            "HOST": os.environ.get("MYSQL_HOST", "127.0.0.1"),
            "PORT": os.environ.get("MYSQL_PORT", "3306"),
            "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "600")),
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
            "TEST": {
                "CHARSET": "utf8mb4",
                "COLLATION": "utf8mb4_unicode_ci",
            },
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "Africa/Nairobi")
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS
CORS_ALLOW_ALL_ORIGINS = os.environ.get("CORS_ALLOW_ALL_ORIGINS", "True").lower() in ("true", "1", "yes")
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]

# Django REST Framework — Architecture 1: Contract-Driven API Gateway
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPageNumberPagination",
    "PAGE_SIZE": int(os.environ.get("API_PAGE_SIZE", "20")),
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.LibraryJWTAuthentication",
        "apps.accounts.authentication.APIKeyAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "EXCEPTION_HANDLER": "apps.common.exceptions.custom_exception_handler",
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    "DATETIME_FORMAT": "%Y-%m-%dT%H:%M:%SZ",
}

# drf-spectacular OpenAPI 3.0.3 Schema Sync (Postman & Contract-Test Compatible)
SPECTACULAR_SETTINGS = {
    "OAS_VERSION": "3.0.3",
    "TITLE": "Kisii University Library Management System API",
    "DESCRIPTION": (
        "COMP 330 Semester Project — Django REST Framework implementation covering all 9 "
        "backend functional architectures: API Gateway, Auth & RBAC, Core Library Domain, "
        "Database Persistence, M-Pesa Payments, External & Mocked Integrations, AI Features, "
        "Notifications, and Background Jobs & Observability."
    ),
    "VERSION": "1.0.0",
    "SERVERS": [
        {
            "url": os.environ.get("API_BASE_URL", "http://127.0.0.1:8000"),
            "description": "Local Django Development Server",
        }
    ],
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v[0-9]",
    "COMPONENT_SPLIT_REQUEST": True,
    "SORT_OPERATIONS": True,
    "TAGS": [
        {"name": "Gateway & Observability", "description": "Health checks, API root discovery, operational metrics, and background job controls"},
        {"name": "Authentication", "description": "User registration, JWT login/refresh/logout, OAuth 2.0 token endpoint, and profile"},
        {"name": "API Keys", "description": "Scoped API key generation and revocation (X-API-Key header)"},
        {"name": "OAuth2 Clients", "description": "OAuth 2.0 client credentials provisioning (Admin)"},
        {"name": "RBAC Users", "description": "Role-based user account management (Admin)"},
        {"name": "Catalog - Categories", "description": "Book subject categories and Dewey classification"},
        {"name": "Catalog - Authors", "description": "Author directory management"},
        {"name": "Catalog - Books", "description": "Catalog CRUD, filtering, availability, and atomic copy inventory"},
        {"name": "Members", "description": "Library member registration, suspension/activation, and borrowing eligibility"},
        {"name": "Circulation - Loans", "description": "Borrow, return, renew, and overdue loan tracking"},
        {"name": "Circulation - Reservations", "description": "Book holds and FIFO waitlist queue management"},
        {"name": "Circulation - Fines", "description": "Overdue/damage fines assessment, manual payment, waiver, and summary"},
        {"name": "Payments - M-Pesa", "description": "Safaricom Daraja STK Push initiation, callback webhook, and transaction queries"},
        {"name": "External Integrations", "description": "Student registry verification and external ISBN metadata lookup/import"},
        {"name": "AI Features", "description": "Recommendations, natural-language smart search, demand forecasting, auto-categorization, and chatbot"},
        {"name": "Notifications", "description": "Email/SMS/In-App notification dispatch, delivery logs, read state, and retries"},
    ],
    "ENUM_NAME_OVERRIDES": {
        "OAuth2GrantTypeEnum": ["password", "client_credentials", "refresh_token"],
        "UserRoleEnum": [
            ("admin", "Administrator"),
            ("librarian", "Librarian"),
            ("member", "Library Member"),
            ("service", "Service Account"),
        ],
        "ChatMessageRoleEnum": [
            ("user", "User"),
            ("assistant", "Assistant"),
            ("system", "System"),
        ],
        "BookStatusEnum": [
            ("available", "Available"),
            ("checked_out", "Checked Out"),
            ("reserved", "Reserved"),
            ("maintenance", "Maintenance"),
            ("archived", "Archived"),
        ],
        "MemberStatusEnum": [
            ("active", "Active"),
            ("suspended", "Suspended"),
            ("expired", "Expired"),
            ("graduated", "Graduated"),
        ],
        "LoanStatusEnum": [
            ("active", "Active"),
            ("returned", "Returned"),
            ("overdue", "Overdue"),
            ("lost", "Lost"),
        ],
        "ReservationStatusEnum": [
            ("pending", "Pending in Queue"),
            ("ready", "Ready for Pickup"),
            ("fulfilled", "Fulfilled"),
            ("cancelled", "Cancelled"),
            ("expired", "Expired"),
        ],
        "FineStatusEnum": [
            ("unpaid", "Unpaid"),
            ("partially_paid", "Partially Paid"),
            ("paid", "Paid"),
            ("waived", "Waived"),
        ],
        "MpesaTransactionStatusEnum": [
            ("initiated", "Initiated"),
            ("pending", "Pending Callback"),
            ("completed", "Completed"),
            ("failed", "Failed"),
            ("cancelled", "Cancelled"),
        ],
        "NotificationStatusEnum": [
            ("pending", "Pending"),
            ("sent", "Sent"),
            ("failed", "Failed"),
            ("read", "Read"),
        ],
        "JobExecutionStatusEnum": [
            ("running", "Running"),
            ("completed", "Completed"),
            ("failed", "Failed"),
        ],
    },
    "SWAGGER_UI_SETTINGS": {
        "deepLinking": True,
        "persistAuthorization": True,
        "displayOperationId": True,
    },
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "apps.common.schema_hooks.postman_compat_postprocess_hook",
    ],
}

# SimpleJWT Configuration
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.environ.get("JWT_ACCESS_MINUTES", "60"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.environ.get("JWT_REFRESH_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# Library Business Rules Configuration
LIBRARY_SETTINGS = {
    "DEFAULT_LOAN_DAYS": int(os.environ.get("LIBRARY_DEFAULT_LOAN_DAYS", "14")),
    "DEFAULT_MAX_BORROW_LIMIT": int(os.environ.get("LIBRARY_DEFAULT_MAX_BORROW_LIMIT", "5")),
    "DEFAULT_MAX_RENEWALS": int(os.environ.get("LIBRARY_DEFAULT_MAX_RENEWALS", "2")),
    "DAILY_OVERDUE_FINE_KES": float(os.environ.get("LIBRARY_DAILY_OVERDUE_FINE_KES", "20.00")),
    "RESERVATION_PICKUP_HOURS": int(os.environ.get("LIBRARY_RESERVATION_PICKUP_HOURS", "48")),
    "DUE_SOON_REMINDER_DAYS": int(os.environ.get("LIBRARY_DUE_SOON_REMINDER_DAYS", "2")),
    "MAX_UNPAID_FINE_BLOCK_KES": float(os.environ.get("LIBRARY_MAX_UNPAID_FINE_BLOCK_KES", "500.00")),
}

# M-Pesa Daraja Integration Configuration (Architecture 5)
MPESA_CONFIG = {
    "MODE": os.environ.get("MPESA_MODE", "mock"),  # "mock" | "sandbox" | "production"
    "CONSUMER_KEY": os.environ.get("MPESA_CONSUMER_KEY", ""),
    "CONSUMER_SECRET": os.environ.get("MPESA_CONSUMER_SECRET", ""),
    "SHORTCODE": os.environ.get("MPESA_SHORTCODE", "174379"),
    "PASSKEY": os.environ.get("MPESA_PASSKEY", "bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919"),
    "CALLBACK_URL": os.environ.get("MPESA_CALLBACK_URL", "https://example.com/api/v1/payments/mpesa/callback/"),
    "WEBHOOK_SECRET": os.environ.get("MPESA_WEBHOOK_SECRET", ""),
    "BASE_URL": os.environ.get("MPESA_BASE_URL", "https://sandbox.safaricom.co.ke"),
    "TIMEOUT_SECONDS": int(os.environ.get("MPESA_TIMEOUT_SECONDS", "15")),
}

# External & Mocked Integrations Configuration (Architecture 6)
EXTERNAL_INTEGRATIONS = {
    "STUDENT_REGISTRY_MODE": os.environ.get("STUDENT_REGISTRY_MODE", "mock"),  # "mock" | "http"
    "STUDENT_REGISTRY_URL": os.environ.get("STUDENT_REGISTRY_URL", ""),
    "STUDENT_REGISTRY_API_KEY": os.environ.get("STUDENT_REGISTRY_API_KEY", ""),
    "ISBN_LOOKUP_MODE": os.environ.get("ISBN_LOOKUP_MODE", "auto"),  # "auto" | "live" | "mock"
    "ISBN_LOOKUP_TIMEOUT": int(os.environ.get("ISBN_LOOKUP_TIMEOUT", "8")),
}

# Notifications Configuration (Architecture 8)
EMAIL_BACKEND = os.environ.get(
    "DJANGO_EMAIL_BACKEND",
    "django.core.mail.backends.locmem.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True").lower() in ("true", "1", "yes")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "library@kisiiuniversity.ac.ke")

SMS_GATEWAY = {
    "PROVIDER": os.environ.get("SMS_PROVIDER", "mock"),  # "mock" | "africastalking" | "webhook"
    "API_KEY": os.environ.get("SMS_API_KEY", ""),
    "USERNAME": os.environ.get("SMS_USERNAME", "sandbox"),
    "SENDER_ID": os.environ.get("SMS_SENDER_ID", "KISII_LIB"),
    "WEBHOOK_URL": os.environ.get("SMS_WEBHOOK_URL", ""),
}

# Celery / Background Jobs Configuration (Architecture 9)
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = os.environ.get("CELERY_TASK_ALWAYS_EAGER", "True").lower() in ("true", "1", "yes")

# Structured Logging Configuration (Architecture 9)
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "apps.common.logging_utils.JSONLogFormatter",
        },
        "verbose": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json" if not DEBUG else "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": LOG_LEVEL,
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": os.environ.get("DJANGO_LOG_LEVEL", "WARNING"),
            "propagate": False,
        },
        "apps": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
    },
}
