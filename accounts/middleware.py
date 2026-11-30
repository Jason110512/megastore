"""Cierra el atajo: una sesión autenticada que NO pasó la verificación en 2 pasos se invalida.

Pasa, por ejemplo, con el login de /django-admin/ o con sesiones anteriores a activar el código por correo. Se cierra la sesión y,
si era una página normal, se manda al inicio de sesión (que sí exige el código).
"""
from django.conf import settings
import time

from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

from . import seguridad as seg
from .seguridad import MFA_OK

LIBRES = ('/static/', '/media/', '/chatbot/', '/accounts/login/', '/accounts/verificar/', '/accounts/correo/',
          '/accounts/reenviar/', '/accounts/logout/', '/accounts/sesion/', '/favicon.ico')


class DosPasosMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (getattr(settings, 'EMAIL_2FA_ENABLED', True) and request.user.is_authenticated
                and not request.session.get(MFA_OK)):
            logout(request)
            if not request.path.startswith(LIBRES):
                return redirect('login')
        return self.get_response(request)


class InactividadMiddleware:
    """Session timeout: cierra la sesión tras N minutos sin actividad (SESSION_IDLE_TIMEOUT, 15 por defecto) y
    al llegar al tiempo máximo absoluto (SESSION_ABSOLUTE_TIMEOUT, 8 h). La consulta de estado de la sesión
    (/accounts/sesion/estado/) NO cuenta como actividad, para que un aviso en pantalla no mantenga viva la sesión."""
    ESTADO = '/accounts/sesion/estado/'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            ahora = time.time()
            idle, _aviso, absoluto = seg.tiempos()
            ultima, inicio = request.session.get(seg.ULTIMA), request.session.get(seg.INICIO)
            if ultima is None or inicio is None:                  # sesión anterior a esta función: se estrena ahora
                request.session[seg.ULTIMA] = ahora
                request.session[seg.INICIO] = inicio or ahora
            else:
                motivo = 'inactividad' if ahora - ultima > idle else ('duracion' if ahora - inicio > absoluto else None)
                if motivo:
                    seg.evento('sesion_expirada', request, usuario=request.user, detalle=motivo)
                    logout(request)
                    if request.path.startswith('/accounts/sesion/'):
                        return JsonResponse({'autenticado': False, 'expirada': motivo})
                    if request.path.startswith('/chatbot/'):
                        return self.get_response(request)         # el chat sigue, ya como invitado
                    return redirect(f"{reverse('login')}?expirada={motivo}")
                if request.path != self.ESTADO and ahora - ultima > 5:
                    request.session[seg.ULTIMA] = ahora
        return self.get_response(request)
