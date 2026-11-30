"""Endpoints JSON del chatbot.

Regla: estos endpoints SIEMPRE responden JSON válido con un mensaje legible,
incluso si algo falla por dentro (el widget nunca debe quedarse colgado).
"""
import json
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .engine import Bot

logger = logging.getLogger(__name__)

SAFE_REPLY = {
    'ok': False,
    'reply': 'Ups, tuve un problema técnico 😅. Intenta de nuevo en un momento; yo sigo aquí.',
    'chips': ['Ayuda', 'Ver productos'], 'cards': [], 'links': [], 'cart_count': None, 'intent': 'error',
}


def _json(data, status=200):
    resp = JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False})
    resp['Cache-Control'] = 'no-store'
    return resp


def _body(request):
    try:
        raw = request.body[:20000]
        data = json.loads(raw.decode('utf-8')) if raw else {}
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001 — JSON inválido: se trata como mensaje vacío
        return {}


@require_POST
def message(request):
    try:
        data = _body(request)
        reply = Bot(request).respond(data.get('message', ''), data.get('action'))
        return _json(reply.as_dict())
    except Exception:  # noqa: BLE001
        logger.exception('chatbot: fallo en endpoint message')
        return _json(SAFE_REPLY)


@ensure_csrf_cookie
@require_GET
def history(request):
    """Historial de la conversación (y mensaje de bienvenida si está vacía). También fija la cookie CSRF."""
    try:
        bot = Bot(request)
        if not bot.state['history']:
            bot.welcome()
        payload = bot.history_payload()
        payload['ok'] = True
        payload['authenticated'] = bool(bot.user)
        return _json(payload)
    except Exception:  # noqa: BLE001
        logger.exception('chatbot: fallo en endpoint history')
        return _json({'ok': False, 'history': [], 'authenticated': False})


@require_POST
def reset(request):
    try:
        bot = Bot(request)
        bot.reset()
        bot.welcome()
        return _json({'ok': True, **bot.history_payload()})
    except Exception:  # noqa: BLE001
        logger.exception('chatbot: fallo en endpoint reset')
        return _json({'ok': False, 'history': []})
