from pathlib import Path
import os
<<<<<<< HEAD

BASE_DIR = Path(__file__).resolve().parent.parent

# Variables privadas (contraseña del correo, etc.) desde el archivo .env de la raíz del proyecto, si existe.
from core.envfile import cargar_env  # noqa: E402
cargar_env(BASE_DIR / '.env')

# En producción define SECRET_KEY en el entorno (también protege los códigos de verificación).
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-megastore-secret-key-change-in-production-2024')

DEBUG = True

ALLOWED_HOSTS = ['*']
=======
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# ── Seguridad ─────────────────────────────────────────────────
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-megastore-secret-key-change-in-production-2024')
DEBUG = os.environ.get('DEBUG', 'True') == 'True'
ALLOWED_HOSTS = os.environ.get('ALLOWED_HOSTS', '*').split(',')
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'crispy_forms',
    'crispy_bootstrap5',
    'store',
    'accounts',
<<<<<<< HEAD
    'chatbot',
=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
<<<<<<< HEAD
    'accounts.middleware.DosPasosMiddleware',   # exige el 2.º paso (código por correo) en toda la tienda
    'accounts.middleware.InactividadMiddleware',   # session timeout (cierre por inactividad)
=======
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'store.context_processors.cart_count',
<<<<<<< HEAD
=======
                'store.context_processors.admin_context',
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

<<<<<<< HEAD
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'megastore_db'),
        'USER': os.environ.get('DB_USER', 'postgres'),
        'PASSWORD': os.environ.get('DB_PASSWORD', 'postgres'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}

# Para correr sin instalar PostgreSQL: USE_SQLITE=1 (lo usan correr.bat / correr.sh). Por defecto: PostgreSQL.
if os.environ.get('USE_SQLITE') == '1':
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}
=======
# ── Base de datos ─────────────────────────────────────────────
# Railway pone DATABASE_URL automáticamente
# En local usa las variables DB_NAME, DB_USER, etc.
DATABASE_URL = os.environ.get('DATABASE_URL')

if DATABASE_URL:
    # Producción (Railway)
    DATABASES = {
        'default': dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            ssl_require=True,
        )
    }
else:
    # Local
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('DB_NAME', 'megastore_db'),
            'USER': os.environ.get('DB_USER', 'megastore_user'),
            'PASSWORD': os.environ.get('DB_PASSWORD', 'megastore123'),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '5432'),
        }
    }
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

AUTH_USER_MODEL = 'accounts.Usuario'

LANGUAGE_CODE = 'es-mx'
TIME_ZONE = 'America/Mexico_City'
USE_I18N = True
USE_TZ = True

<<<<<<< HEAD
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

=======
# ── Archivos estáticos ────────────────────────────────────────
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# ── Media ─────────────────────────────────────────────────────
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap5'
CRISPY_TEMPLATE_PACK = 'bootstrap5'

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/catalogo/'
LOGOUT_REDIRECT_URL = '/accounts/login/'

<<<<<<< HEAD
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# ── Correo electrónico (django.core.mail): código de verificación y recuperación de contraseña ──────────────
# Sin credenciales funciona en MODO DESARROLLO: el correo NO sale, se imprime en la consola del servidor (y con DEBUG el
# código de verificación también aparece en pantalla). Para envío REAL llena EMAIL_HOST_USER y EMAIL_HOST_PASSWORD en el
# archivo .env (ver README_CORREO.md): el backend SMTP se activa solo. EMAIL_BACKEND=console fuerza el modo desarrollo.
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND') or (
    'django.core.mail.backends.smtp.EmailBackend' if (EMAIL_HOST_USER and EMAIL_HOST_PASSWORD)
    else 'django.core.mail.backends.console.EmailBackend')
if EMAIL_BACKEND == 'console':                      # atajo: EMAIL_BACKEND=console
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
elif EMAIL_BACKEND == 'smtp':
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_USE_SSL = os.environ.get('EMAIL_USE_SSL') == '1'          # puerto 465
EMAIL_USE_TLS = (os.environ.get('EMAIL_USE_TLS', '1') != '0') and not EMAIL_USE_SSL   # puerto 587 (no pueden ir los dos)
EMAIL_TIMEOUT = 10                                               # el envío nunca deja la página colgada
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL') or (
    f'Mega Store <{EMAIL_HOST_USER}>' if EMAIL_HOST_USER else 'Mega Store <no-reply@megastore.com>')

# ── Google Maps API Key ───────────────────────────────────────
# Google Maps no requerido — usamos Leaflet/OpenStreetMap (gratuito)


# ── Chatbot (Mega, asistente virtual) ────────────────────────
# Funciona 100% local, sin configuración. OPCIONAL: para conversación abierta con IA define la
# variable de entorno ANTHROPIC_API_KEY (o descomenta estas líneas). Si la IA falla o no hay
# internet, el bot sigue funcionando con su motor local.
# CHATBOT_LLM_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')
# CHATBOT_LLM_MODEL = 'claude-sonnet-5-5'

# Los mosaicos del mapa (OpenStreetMap) exigen el encabezado Referer; el valor por defecto de Django
# (same-origin) lo oculta y OSM responde 403 "Access blocked". Este valor lo envía solo como origen.
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

# ── Seguridad: verificación en 2 pasos por correo electrónico ────────────────────────────────────────────
# EMAIL_2FA=0 la desactiva. El envío usa EMAIL_BACKEND (arriba): consola en desarrollo, SMTP real con credenciales.
EMAIL_2FA_ENABLED = os.environ.get('EMAIL_2FA', '1') != '0'
# Espera entre códigos: 5 s en modo desarrollo (cómodo para demostrar) y 30 s con correo real; se cambia con CODIGO_RESEND_SECONDS.
CODIGO_RESEND_SECONDS = int(os.environ.get('CODIGO_RESEND_SECONDS', 5 if EMAIL_BACKEND.endswith('console.EmailBackend') else 30))
# Reglas (valores por defecto): código de 5 min (CODIGO_TTL), 5 intentos (CODIGO_MAX_INTENTOS), reenvío cada 30 s, bloqueo de 15 min tras 5 fallos.
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'          # (la cookie CSRF debe seguir legible: el chatbot la usa)
SESSION_COOKIE_AGE = 60 * 60 * 8       # tope de la cookie: 8 horas
# Session timeout (en segundos; se pueden cambiar con variables de entorno):
SESSION_IDLE_TIMEOUT = int(os.environ.get('SESSION_IDLE_TIMEOUT', 900))      # cierre por inactividad: 15 min
SESSION_IDLE_WARNING = int(os.environ.get('SESSION_IDLE_WARNING', 60))       # aviso en pantalla: 1 min antes
SESSION_ABSOLUTE_TIMEOUT = int(os.environ.get('SESSION_ABSOLUTE_TIMEOUT', 28800))   # duración máxima: 8 h
# Account lockout: LOGIN_MAX_FALLOS=5 fallos por usuario (LOGIN_MAX_FALLOS_IP=25 por IP) en LOGIN_LOCK_WINDOW=900 s → bloqueo de 15 min.
if os.environ.get('SECURE_COOKIES') == '1':   # actívalo cuando uses HTTPS
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
=======
# ── Email ─────────────────────────────────────────────────────
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = 'Mega Store <no-reply@megastore.com>'

# ── CSRF para Railway ─────────────────────────────────────────
CSRF_TRUSTED_ORIGINS = os.environ.get(
    'CSRF_TRUSTED_ORIGINS',
    'http://localhost:8000'
).split(',')
>>>>>>> e9e4bc133ac0e615a199ab06503e724d68879b35
