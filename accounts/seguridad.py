"""Verificación en 2 pasos por correo electrónico y protección de acceso.

Reglas (todas ajustables en settings):
  * Código de 6 dígitos, vence en 5 minutos, de un solo uso, máx. 5 intentos por código.
  * El código NO se guarda: solo un HMAC-SHA256 con sal y la SECRET_KEY; se compara en tiempo constante.
  * Reenvío: 30 s de espera; máx. 5 correos por hora por usuario, 5 por dirección y 20 por IP.
  * Bloqueo temporal: 5 contraseñas fallidas por usuario (o 25 por IP) en 15 minutos → 15 minutos de bloqueo.
  * Entre la contraseña y el código la persona NO tiene sesión iniciada (solo un "pase" de 10 minutos).
"""
import hashlib
import hmac
import logging
import math
import secrets
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import login
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import correo as mail
from .models import CodigoVerificacion, EventoSeguridad, IntentoAcceso

logger = logging.getLogger(__name__)

MFA_OK = 'mfa_ok'          # la sesión completó los 2 pasos
PREAUTH = 'mfa_pre'        # contraseña correcta, falta el código
DEV_CODE = 'mfa_dev_code'  # solo modo desarrollo (backend de correo = consola)
ULTIMA = 'sesion_ultima'   # última actividad (para el cierre por inactividad)
INICIO = 'sesion_inicio'   # cuándo empezó la sesión (para el tiempo máximo)


def _cfg(name, default):
    return getattr(settings, name, default)


def habilitado():
    return bool(_cfg('EMAIL_2FA_ENABLED', True))


def evento(tipo, request=None, usuario=None, username='', detalle=''):
    """Anota un evento en la bitácora. Nunca debe romper el flujo de acceso y jamás recibe contraseñas ni códigos."""
    try:
        ip = ip_cliente(request) if request is not None else ''
        EventoSeguridad.objects.create(tipo=tipo, usuario=usuario if (usuario and usuario.pk) else None,
                                       username=(username or (usuario.username if usuario else ''))[:150],
                                       ip=ip or None, detalle=str(detalle)[:200])
        logger.info('[seguridad] %s usuario=%s ip=%s %s', tipo, username or (usuario.username if usuario else '-'), ip or '-', detalle)
    except Exception:  # noqa: BLE001
        logger.exception('No se pudo registrar el evento de seguridad')


def ip_cliente(request):
    if _cfg('TRUST_X_FORWARDED_FOR', False):                     # solo detrás de un proxy de confianza
        fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if fwd:
            return fwd.split(',')[0].strip()[:45]
    return (request.META.get('REMOTE_ADDR') or '')[:45]


# ── bloqueo por intentos fallidos ─────────────────────────────────────────
def _ventana():
    return timedelta(seconds=_cfg('LOGIN_LOCK_WINDOW', 900))


def _clave_u(username):
    return 'u:' + (username or '').strip().lower()[:150]


def _restante(clave, limite):
    """Minutos de bloqueo que faltan para `clave` (0 = no está bloqueada)."""
    ahora = timezone.now()
    recientes = list(IntentoAcceso.objects.filter(clave=clave, momento__gte=ahora - _ventana())
                     .order_by('-momento').values_list('momento', flat=True)[:limite + 1])
    if len(recientes) < limite:
        return 0
    falta = (recientes[0] + _ventana() - ahora).total_seconds()
    return max(1, math.ceil(falta / 60)) if falta > 0 else 0


def minutos_bloqueo(username, ip):
    return max(_restante(_clave_u(username), _cfg('LOGIN_MAX_FALLOS', 5)),
               _restante('ip:' + ip, _cfg('LOGIN_MAX_FALLOS_IP', 25)))


def intentos_restantes(username):
    """Cuántos fallos más se permiten antes del bloqueo (igual para cuentas que existen y que no: no revela nada)."""
    usados = IntentoAcceso.objects.filter(clave=_clave_u(username), momento__gte=timezone.now() - _ventana()).count()
    return max(0, _cfg('LOGIN_MAX_FALLOS', 5) - usados)


def registrar_fallo(username, ip):
    IntentoAcceso.objects.bulk_create([IntentoAcceso(clave=_clave_u(username)), IntentoAcceso(clave='ip:' + ip)])
    IntentoAcceso.objects.filter(momento__lt=timezone.now() - timedelta(days=1)).delete()   # limpieza


def limpiar_fallos(username):
    IntentoAcceso.objects.filter(clave=_clave_u(username)).delete()


# ── códigos por correo ───────────────────────────────────────────────────────────
def _hash(sal, codigo):
    return hmac.new(settings.SECRET_KEY.encode(), (sal + ':' + codigo).encode(), hashlib.sha256).hexdigest()


def enviar_codigo(usuario, correo, proposito, request):
    """Crea y envía un código. Devuelve (ok, mensaje_de_error, codigo_solo_en_desarrollo)."""
    ahora = timezone.now()
    ip = ip_cliente(request)
    previos = CodigoVerificacion.objects.filter(usuario=usuario)
    ultimo = previos.order_by('-creado').first()
    espera = _cfg('CODIGO_RESEND_SECONDS', 30)
    if ultimo and (ahora - ultimo.creado).total_seconds() < espera:
        faltan = math.ceil(espera - (ahora - ultimo.creado).total_seconds())
        return False, f'Espera {faltan} segundos antes de pedir otro código.', None
    hora = ahora - timedelta(hours=1)
    if (previos.filter(creado__gte=hora).count() >= _cfg('CODIGO_MAX_POR_HORA_USUARIO', 5)
            or CodigoVerificacion.objects.filter(correo=correo, creado__gte=hora).count() >= _cfg('CODIGO_MAX_POR_HORA_CORREO', 5)
            or CodigoVerificacion.objects.filter(ip=ip, creado__gte=hora).count() >= _cfg('CODIGO_MAX_POR_HORA_IP', 20)):
        return False, 'Hiciste demasiadas solicitudes de código. Intenta de nuevo en un rato.', None

    codigo = f'{secrets.randbelow(10 ** 6):06d}'
    sal = secrets.token_hex(8)
    with transaction.atomic():
        previos.filter(usado=False).update(usado=True)                     # solo el último código sirve
        fila = CodigoVerificacion.objects.create(usuario=usuario, correo=correo, proposito=proposito, sal=sal,
                                        codigo_hash=_hash(sal, codigo), ip=ip or None,
                                        expira=ahora + timedelta(seconds=_cfg('CODIGO_TTL', 300)))
    minutos = _cfg('CODIGO_TTL', 300) // 60
    try:
        mail.enviar_codigo(correo, codigo, minutos, proposito)
    except mail.CorreoError as exc:
        fila.usado = True
        fila.save(update_fields=['usado'])
        logger.error('No se pudo enviar el correo: %s %s', exc, exc.pista)
        evento('correo_error', request, usuario=usuario, detalle=exc.pista or str(exc))
        return False, 'No pudimos enviar el correo. Revisa tu dirección e inténtalo de nuevo.', None
    evento('codigo_enviado', request, usuario=usuario, detalle=f'{proposito} · {mail.enmascarar(correo)}')
    dev = codigo if (mail.es_desarrollo() and settings.DEBUG) else None
    return True, '', dev


def verificar_codigo(usuario, proposito, ingresado):
    """Devuelve (estado, intentos_restantes). Estados: ok | incorrecto | agotado | expirado | sin_codigo."""
    maximo = _cfg('CODIGO_MAX_INTENTOS', 5)
    with transaction.atomic():
        fila = (CodigoVerificacion.objects.select_for_update()
                .filter(usuario=usuario, proposito=proposito, usado=False).order_by('-creado').first())
        if not fila:
            return 'sin_codigo', 0
        if fila.expira <= timezone.now():
            fila.usado = True
            fila.save(update_fields=['usado'])
            return 'expirado', 0
        if fila.intentos >= maximo:
            return 'agotado', 0
        CodigoVerificacion.objects.filter(pk=fila.pk).update(intentos=F('intentos') + 1)
        if hmac.compare_digest(_hash(fila.sal, str(ingresado)), fila.codigo_hash):
            fila.usado = True
            fila.save(update_fields=['usado'])
            return 'ok', maximo
        restantes = maximo - (fila.intentos + 1)
        if restantes <= 0:
            fila.usado = True
            fila.save(update_fields=['usado'])
            return 'agotado', 0
        return 'incorrecto', restantes


# ── "pase" entre la contraseña y el código ────────────────────────────────
def iniciar_preauth(request, usuario):
    request.session.cycle_key()                                   # evita fijación de sesión
    request.session[PREAUTH] = {'uid': usuario.pk, 't': time.time()}
    request.session.pop(DEV_CODE, None)


def usuario_preauth(request):
    from .models import Usuario
    data = request.session.get(PREAUTH)
    if not isinstance(data, dict):
        return None
    if time.time() - float(data.get('t', 0)) > _cfg('CODIGO_PREAUTH_TTL', 600):
        limpiar_preauth(request)
        return None
    try:
        user = Usuario.objects.get(pk=data.get('uid'), is_active=True)
    except (Usuario.DoesNotExist, TypeError, ValueError):
        limpiar_preauth(request)
        return None
    return user


def limpiar_preauth(request):
    request.session.pop(PREAUTH, None)
    request.session.pop(DEV_CODE, None)


def marcar_sesion(request):
    """Arranca los relojes de la sesión (inactividad y tiempo máximo)."""
    ahora = time.time()
    request.session[ULTIMA] = ahora
    request.session[INICIO] = ahora


def tiempos():
    return (_cfg('SESSION_IDLE_TIMEOUT', 900), _cfg('SESSION_IDLE_WARNING', 60), _cfg('SESSION_ABSOLUTE_TIMEOUT', 28800))


def estado_sesion(request):
    """Segundos que le quedan a la sesión por inactividad (no cuenta como actividad)."""
    idle, aviso, _abs = tiempos()
    ultima = request.session.get(ULTIMA) or time.time()
    return {'autenticado': True, 'restante': max(0, int(idle - (time.time() - ultima))), 'timeout': idle, 'aviso': aviso}


def completar_login(request, usuario):
    """Segundo paso superado: ahora sí se inicia la sesión."""
    limpiar_preauth(request)
    login(request, usuario)                                       # rota la clave de sesión
    request.session[MFA_OK] = True
    marcar_sesion(request)
    evento('login_ok', request, usuario=usuario, detalle='2 pasos completados')
