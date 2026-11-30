#!/usr/bin/env python3
"""Instala el chatbot «Mega» en tu proyecto sin pisar tus cambios.

Uso (desde la carpeta donde está manage.py):

    python instalar_chatbot.py

Qué hace (y solo eso):
  1. core/settings.py  → agrega 'chatbot' a INSTALLED_APPS y SECURE_REFERRER_POLICY (arregla el mapa).
  2. core/urls.py      → agrega path('chatbot/', include('chatbot.urls')).
  3. templates/**.html → agrega {% include 'chatbot/widget.html' %} antes de </body> y un script mínimo en <head>
                         que aplica el modo nocturno guardado sin parpadeo, en cada página completa.

Es seguro ejecutarlo varias veces (si algo ya está instalado, lo omite) y guarda una copia de cada
archivo que modifica en la carpeta  backup_antes_chatbot_<fecha>/.
"""
import ast
import datetime
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent
INCLUDE = "{% include 'chatbot/widget.html' %}\n"
EARLY = ("<script>try{if(JSON.parse(localStorage.getItem('megastore.a11y.v2')||'{}').dark===true)"
         "document.documentElement.classList.add('a11y-dark')}catch(e){}</script>\n")   # evita el parpadeo del modo nocturno
SETTINGS_NOTE = """

# ── Chatbot (Mega, asistente virtual) ────────────────────────
# Funciona 100% local, sin configuración. OPCIONAL: para conversación abierta con IA define la
# variable de entorno ANTHROPIC_API_KEY (o descomenta estas líneas). Si la IA falla o no hay
# internet, el bot sigue funcionando con su motor local.
# CHATBOT_LLM_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')
# CHATBOT_LLM_MODEL = 'claude-sonnet-5-5'
"""

_backup_dir = None
_log = []


def backup(path: pathlib.Path):
    global _backup_dir
    if _backup_dir is None:
        _backup_dir = ROOT / f"backup_antes_chatbot_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    dest = _backup_dir / path.relative_to(ROOT)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)


def write_checked(path: pathlib.Path, new_text: str):
    """Escribe el archivo; si es .py y quedó con error de sintaxis, restaura el original."""
    old_text = path.read_text(encoding='utf-8')
    backup(path)
    path.write_text(new_text, encoding='utf-8')
    if path.suffix == '.py':
        try:
            ast.parse(new_text)
        except SyntaxError as exc:
            path.write_text(old_text, encoding='utf-8')
            raise SystemExit(f"✗ No pude editar {path.name} de forma segura ({exc}). Quedó como estaba. "
                             "Agrega los cambios a mano (ver README_CHATBOT.md).")


def step_settings():
    path = ROOT / 'core' / 'settings.py'
    if not path.exists():
        _log.append(('✗', 'core/settings.py no encontrado: agrega \'chatbot\' a INSTALLED_APPS a mano'))
        return
    text = path.read_text(encoding='utf-8')
    m = re.search(r'INSTALLED_APPS\s*=\s*\[', text)
    if not m:
        _log.append(('✗', 'No encontré INSTALLED_APPS: agrega \'chatbot\' a mano'))
        return
    end = text.index(']', m.end())
    body = text[m.end():end]
    new = text
    changed = False
    if not re.search(r"""['"]chatbot(\.apps\.ChatbotConfig)?['"]""", body):
        stripped = body.rstrip()
        sep = '' if (stripped.endswith(',') or not stripped.strip()) else ','
        new = text[:m.end()] + stripped + sep + "\n    'chatbot',\n" + text[end:]
        changed = True
    if 'SECURE_REFERRER_POLICY' not in new:   # arregla el 403 "Access blocked" de los mosaicos del mapa (OSM)
        new = new.rstrip('\n') + "\n\n# OpenStreetMap exige el encabezado Referer; el valor por defecto de Django lo oculta.\nSECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'\n"
        changed = True
    if 'CHATBOT_LLM' not in new:
        new = new.rstrip('\n') + '\n' + SETTINGS_NOTE
        changed = True
    if changed:
        write_checked(path, new)
        _log.append(('✓', 'core/settings.py: app «chatbot» registrada'))
    else:
        _log.append(('=', 'core/settings.py: ya estaba instalado'))


def step_urls():
    path = ROOT / 'core' / 'urls.py'
    if not path.exists():
        _log.append(('✗', 'core/urls.py no encontrado: agrega path(\'chatbot/\', include(\'chatbot.urls\')) a mano'))
        return
    text = path.read_text(encoding='utf-8')
    if 'chatbot.urls' in text:
        _log.append(('=', 'core/urls.py: ya estaba instalado'))
        return
    # asegurar que `include` esté importado
    imp = re.search(r'^from django\.urls import ([^\n]+)$', text, re.M)
    if imp and not re.search(r'\binclude\b', imp.group(1)):
        text = text[:imp.start()] + f"from django.urls import {imp.group(1).rstrip()}, include" + text[imp.end():]
    elif not imp:
        text = 'from django.urls import include, path\n' + text
    up = re.search(r'urlpatterns\s*=\s*\[', text)
    if not up:
        _log.append(('✗', 'No encontré urlpatterns en core/urls.py: agrega la ruta a mano'))
        return
    text = text[:up.end()] + "\n    path('chatbot/', include('chatbot.urls'))," + text[up.end():]
    write_checked(path, text)
    _log.append(('✓', "core/urls.py: ruta 'chatbot/' agregada"))


def step_templates():
    tdir = ROOT / 'templates'
    if not tdir.exists():
        _log.append(('✗', 'No encontré la carpeta templates/'))
        return
    done, skipped = [], 0
    for f in sorted(tdir.rglob('*.html')):
        rel = f.relative_to(tdir)
        if rel.parts[0] == 'chatbot' or 'email' in f.name:
            continue
        text = f.read_text(encoding='utf-8')
        if '</body>' not in text:
            continue
        changed = False
        if 'megastore.a11y.v2' not in text:                 # script anticipado dentro de <head>
            m = re.search(r'<head[^>]*>', text)
            if m:
                text = text[:m.end()] + '\n' + EARLY.rstrip('\n') + text[m.end():]
                changed = True
        if 'chatbot/widget.html' in text:
            if not changed:
                skipped += 1
                continue
            write_checked(f, text)
            done.append(str(rel))
            continue
        i = text.rfind('</body>')
        write_checked(f, text[:i] + INCLUDE + text[i:])
        done.append(str(rel))
    if done:
        _log.append(('✓', f"templates: widget agregado en {len(done)} página(s): {', '.join(done)}"))
    if skipped:
        _log.append(('=', f'templates: {skipped} página(s) ya lo tenían'))
    if not done and not skipped:
        _log.append(('✗', 'No encontré páginas con </body>: agrega {% include \'chatbot/widget.html\' %} a mano'))


def main():
    if not (ROOT / 'manage.py').exists():
        sys.exit('✗ Ejecuta este script desde la carpeta del proyecto (donde está manage.py).')
    for needed in ('chatbot/engine.py', 'templates/chatbot/widget.html', 'static/js/chatbot.js',
                   'static/js/accesibilidad.js', 'static/css/accesibilidad.css'):
        if not (ROOT / needed).exists():
            sys.exit(f'✗ Falta {needed}. Copia primero TODO el contenido del zip sobre tu proyecto.')
    step_settings()
    step_urls()
    step_templates()
    print('\nInstalación del chatbot')
    print('-----------------------')
    for mark, msg in _log:
        print(f' {mark} {msg}')
    if _backup_dir:
        print(f'\n Copias de respaldo en: {_backup_dir.name}/')
    if any(m == '✗' for m, _ in _log):
        print('\n⚠ Hubo pasos que debes hacer a mano (ver arriba y README_CHATBOT.md).')
    else:
        print('\n¡Listo! Ahora arranca tu servidor:  python manage.py runserver')
        print('(En producción con WhiteNoise: python manage.py collectstatic)')


if __name__ == '__main__':
    main()
