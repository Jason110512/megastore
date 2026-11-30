"""Envío del código de verificación por correo electrónico con la librería de correo de Django (django.core.mail).

El destino real lo decide EMAIL_BACKEND (core/settings.py):
  * console (por defecto, sin credenciales) → MODO DESARROLLO: no sale ningún correo; el mensaje se imprime en la
    consola del servidor y, con DEBUG, el código también aparece en pantalla.
  * smtp → envío REAL por tu servidor SMTP (Gmail, Outlook, etc.). Se activa solo al definir EMAIL_HOST_USER y
    EMAIL_HOST_PASSWORD en el archivo .env (ver README_CORREO.md).
"""
import logging
import smtplib
import socket

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.core.validators import validate_email
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)

BACKEND_CONSOLA = 'django.core.mail.backends.console.EmailBackend'


class CorreoError(Exception):
    """No se pudo enviar el correo. `pista` explica (en español) cómo arreglarlo."""

    def __init__(self, mensaje, pista=''):
        super().__init__(mensaje)
        self.pista = pista


PISTA_AUTH = ('El servidor rechazó el usuario o la contraseña: revisa EMAIL_HOST_USER y EMAIL_HOST_PASSWORD en el .env. '
              'Con Gmail NO sirve tu contraseña normal: necesitas una «contraseña de aplicación» (requiere la verificación en 2 pasos de Google).')
PISTA_DESTINO = 'El servidor no aceptó la dirección de destino: revisa que el correo esté bien escrito.'
PISTA_RED = ('No se pudo conectar al servidor de correo: revisa EMAIL_HOST y EMAIL_PORT (Gmail: smtp.gmail.com y 587 con TLS), '
             'tu conexión a internet y que ningún firewall bloquee ese puerto.')
PISTA_TLS = 'Falló el cifrado: usa EMAIL_PORT=587 con EMAIL_USE_TLS=1, o bien EMAIL_PORT=465 con EMAIL_USE_SSL=1 (no los dos a la vez).'
PISTA_REMITENTE = 'El servidor no aceptó al remitente: DEFAULT_FROM_EMAIL debe ser el mismo correo de EMAIL_HOST_USER (o uno autorizado).'


def normalizar_correo(raw):
    """' Ana@Correo.COM ' → 'ana@correo.com'. Devuelve None si no parece un correo válido."""
    s = str(raw or '').strip().lower()
    if not s or len(s) > 254 or ' ' in s:
        return None
    try:
        validate_email(s)
    except ValidationError:
        return None
    return s


def enmascarar(correo):
    """'jason@gmail.com' → 'j••••@gmail.com' (nunca se muestra el correo completo)."""
    correo = str(correo or '')
    usuario, _, dominio = correo.partition('@')
    if not usuario or not dominio:
        return '••••'
    return f"{usuario[0]}{'•' * min(max(len(usuario) - 1, 3), 6)}@{dominio}"


def es_desarrollo():
    """True solo con el backend de consola: con un servidor real (SMTP) el código NUNCA se muestra en pantalla."""
    return getattr(settings, 'EMAIL_BACKEND', BACKEND_CONSOLA) == BACKEND_CONSOLA


def _pista(exc):
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return PISTA_AUTH
    if isinstance(exc, (smtplib.SMTPRecipientsRefused,)):
        return PISTA_DESTINO
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return PISTA_REMITENTE
    if isinstance(exc, (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected, socket.gaierror, TimeoutError, ConnectionError)):
        return PISTA_RED
    if isinstance(exc, (smtplib.SMTPNotSupportedError, smtplib.SMTPHeloError)) or 'ssl' in type(exc).__name__.lower():
        return PISTA_TLS
    if isinstance(exc, OSError):
        return PISTA_RED
    return ''


def enviar_correo(destino, asunto, texto, html=None):
    """Manda un correo con django.core.mail. Cualquier fallo se convierte en CorreoError (sin credenciales en el mensaje)."""
    mensaje = EmailMultiAlternatives(asunto, texto, getattr(settings, 'DEFAULT_FROM_EMAIL', None), [destino])
    if html:
        mensaje.attach_alternative(html, 'text/html')
    try:
        mensaje.send(fail_silently=False)
    except (smtplib.SMTPException, OSError, ValueError) as exc:     # nunca se registran credenciales ni el texto del código
        raise CorreoError(f'No se pudo enviar el correo ({type(exc).__name__}).', pista=_pista(exc)) from exc


def enviar_codigo(destino, codigo, minutos, proposito='login'):
    """Correo con el código de verificación de 6 dígitos."""
    ctx = {'codigo': codigo, 'minutos': minutos, 'proposito': proposito}
    enviar_correo(destino, f'Mega Store: tu código de verificación es {codigo}',
                  render_to_string('accounts/email_codigo.txt', ctx),
                  render_to_string('accounts/email_codigo.html', ctx))
