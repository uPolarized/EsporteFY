from pathlib import Path
import environ
import os

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env()
environ.Env.read_env(os.path.join(BASE_DIR, '.env'))

OPENWEATHER_API_KEY = env('OPENWEATHER_API_KEY', default=None)
NEWS_API_KEY = env('NEWS_API_KEY', default=None)
GIPHY_API_KEY = env('GIPHY_API_KEY', default='dc6zaTOxFJmzC')
SECRET_KEY = env('SECRET_KEY')
DEBUG = env.bool('DEBUG', default=False)

RECAPTCHA_REQUIRED_SCORE = 0.5

# --- Configuração Híbrida ---
# URL usada pelas Views do Django para publicar mensagens no Redis
REDIS_URL = env('REDIS_URL', default='redis://redis:6379/0')
SOCIAL_CONTENT_ENCRYPTION_KEY = env('SOCIAL_CONTENT_ENCRYPTION_KEY', default='')
SOCIAL_ALLOWED_GIF_HOSTS = tuple(env.list('SOCIAL_ALLOWED_GIF_HOSTS', default=[
    'giphy.com',
    'giphyusercontent.com',
    'media.tenor.com',
    'tenor.com',
]))

ALLOWED_HOSTS = [
    "localhost",
    "127.0.0.1",
    ".ngrok-free.app",
    ".onrender.com",
]
CSRF_TRUSTED_ORIGINS = [
    "http://localhost:8000",
]

# Render: host publico injetado pela plataforma + extras via env.
_render_host = env('RENDER_EXTERNAL_HOSTNAME', default='')
if _render_host:
    ALLOWED_HOSTS.append(_render_host)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_render_host}")
ALLOWED_HOSTS += env.list('EXTRA_ALLOWED_HOSTS', default=[])
CSRF_TRUSTED_ORIGINS += env.list('EXTRA_CSRF_TRUSTED_ORIGINS', default=[])

# URL base do servico de chat/notificacoes (ex.: wss://esportefy-chat.onrender.com).
# Vazio = comportamento local (mesmo host, porta 8080).
REALTIME_WS_URL = env('REALTIME_WS_URL', default='').rstrip('/')
# Em hospedagem sem SMTP (Render free) permite entrar sem e-mail verificado.
FEED_REQUIRE_VERIFIED_EMAIL = env.bool('FEED_REQUIRE_VERIFIED_EMAIL', default=True)
# Uploads ficam em disco efemero no Render; serve via Django (demo).
SERVE_MEDIA = env.bool('SERVE_MEDIA', default=DEBUG)


SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

INSTALLED_APPS = [
    'django_recaptcha',
    'rest_framework',
    'django_filters',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'app',
    'quadras',
    'partidas',
    'perfis',
    'social.apps.SocialConfig',
    'conteudo',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'allauth.socialaccount.providers.github',
    'crispy_forms',
    'crispy_bootstrap5',
]

# Recarga automática do navegador somente no ambiente de desenvolvimento.
if DEBUG:
    INSTALLED_APPS.append('django_browser_reload')

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'esportefy.security_headers.SecurityHeadersMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'perfis.middleware.RequireTwoFactorMiddleware',
    'perfis.middleware.TrackSessionSecurityMetadataMiddleware',
    'perfis.middleware.RequireLgpdConsentMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# Deve vir depois do GZipMiddleware e só é ativado com DEBUG=True.
if DEBUG:
    MIDDLEWARE.append('django_browser_reload.middleware.BrowserReloadMiddleware')
else:
    # Estaticos em producao (Render): WhiteNoise logo apos o SecurityMiddleware.
    MIDDLEWARE.insert(1, 'whitenoise.middleware.WhiteNoiseMiddleware')

ROOT_URLCONF = 'esportefy.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'app' / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.template.context_processors.debug',
                'esportefy.context_processors.recaptcha_keys', 
                'esportefy.context_processors.login_greeting_popup',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'esportefy.wsgi.application'

DATABASES = {'default': env.db('DATABASE_URL')}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'pt-br'
USE_TZ = True
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG else "whitenoise.storage.CompressedStaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
SITE_ID = 1
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

LOGIN_REDIRECT_URL = '/feed/'
LOGOUT_REDIRECT_URL = '/'

ACCOUNT_SIGNUP_FIELDS = ['email*', 'username*', 'password1*', 'password2*']
ACCOUNT_LOGIN_METHODS = {'username', 'email'}
ACCOUNT_EMAIL_VERIFICATION = 'optional'
SOCIALACCOUNT_AUTO_SIGNUP = False
SOCIALACCOUNT_EMAIL_VERIFICATION = 'none'
ACCOUNT_SIGNUP_FORM_CLASS = 'perfis.signup_form.CustomSignupForm'
ACCOUNT_ADAPTER = 'perfis.adapters.AsyncAccountAdapter'

ACCOUNT_FORMS = {
    "set_password": "perfis.forms.SetPasswordCaptchaForm",
    "change_password": "perfis.forms.ChangePasswordCaptchaForm",
    "reset_password": "perfis.forms.CustomResetPasswordForm",
}

RECAPTCHA_PUBLIC_KEY = env('RECAPTCHA_PUBLIC_KEY', default='')
RECAPTCHA_PRIVATE_KEY = env('RECAPTCHA_PRIVATE_KEY', default='')
RECAPTCHA_USE_SSL = True

SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
    },
    "github": {},
}

# CHANNEL_LAYERS REMOVIDO - Não usamos mais o Channels, usamos FastAPI+Redis direto.

EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USE_TLS = True 
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='') 
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='') 
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER 
EMAIL_TIMEOUT = 10
ACCOUNT_CONFIRM_EMAIL_ON_GET = True

# Segurança padrão para produção (ajuste por variável de ambiente).
SECURE_SSL_REDIRECT = env.bool('SECURE_SSL_REDIRECT', default=not DEBUG)
SESSION_COOKIE_SECURE = env.bool('SESSION_COOKIE_SECURE', default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool('CSRF_COOKIE_SECURE', default=not DEBUG)
SECURE_HSTS_SECONDS = env.int('SECURE_HSTS_SECONDS', default=31536000 if not DEBUG else 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', default=not DEBUG)
SECURE_HSTS_PRELOAD = env.bool('SECURE_HSTS_PRELOAD', default=not DEBUG)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
REFERRER_POLICY = 'strict-origin-when-cross-origin'
SESSION_COOKIE_HTTPONLY = True

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

REST_FRAMEWORK = {
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
}

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'esportefy-local-cache',
        'TIMEOUT': 300,
        'OPTIONS': {
            'MAX_ENTRIES': 1000,
        },
    }
}

# Limites de upload para mídia social (posts/comentários)
SOCIAL_IMAGE_MAX_UPLOAD_BYTES = env.int('SOCIAL_IMAGE_MAX_UPLOAD_BYTES', default=5 * 1024 * 1024)
SOCIAL_ALLOWED_IMAGE_MIME_TYPES = tuple(env.list('SOCIAL_ALLOWED_IMAGE_MIME_TYPES', default=[
    'image/jpeg',
    'image/png',
    'image/webp',
    'image/gif',
]))

# CSP em modo report-only para observabilidade sem bloquear produção.
CSP_REPORT_ONLY_ENABLED = env.bool('CSP_REPORT_ONLY_ENABLED', default=True)
CSP_REPORT_ONLY_POLICY = env(
    'CSP_REPORT_ONLY_POLICY',
    default=(
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://www.google.com https://www.gstatic.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
        "img-src 'self' data: blob: https://upload.wikimedia.org https:; "
        "font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
        "connect-src 'self' https: ws: wss:; "
        "media-src 'self' data: https:; "
        "frame-src 'self' https://www.google.com https://www.gstatic.com; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "report-uri /security/csp-report/;"
    )
)
