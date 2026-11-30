"""Configuración del chatbot (todo es opcional; hay valores por defecto)."""
import os

from django.conf import settings


def _get(name, default):
    return getattr(settings, name, default)


def llm_api_key():
    """Si hay API key, el bot usa IA (Claude) para conversación abierta."""
    return _get('CHATBOT_LLM_API_KEY', '') or os.environ.get('ANTHROPIC_API_KEY', '')


def llm_model():
    return _get('CHATBOT_LLM_MODEL', os.environ.get('CHATBOT_LLM_MODEL', 'claude-sonnet-5-5'))


def llm_timeout():
    return float(_get('CHATBOT_LLM_TIMEOUT', 8))


# Límites de seguridad / robustez
MAX_INPUT_CHARS = 500          # longitud máxima de un mensaje
MAX_HISTORY = 30               # mensajes guardados en la sesión
RATE_LIMIT_MESSAGES = 20       # mensajes permitidos...
RATE_LIMIT_WINDOW = 60         # ...por ventana de estos segundos
