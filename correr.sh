#!/usr/bin/env bash
# Mega Store — arranque de un solo paso (Linux / Mac). No necesita PostgreSQL: usa SQLite.
set -e
cd "$(dirname "$0")"
PY=python3; command -v python3 >/dev/null 2>&1 || PY=python
if [ ! -f venv/bin/activate ]; then
  echo "Creando entorno virtual..."; rm -rf venv; $PY -m venv venv
fi
source venv/bin/activate
echo "Instalando dependencias (solo tarda la primera vez)..."
pip install -q -r requirements.txt
export USE_SQLITE=1
python manage.py migrate --noinput
python setup_data.py
echo ""
echo "=============================================================="
echo "  Abre en tu navegador:  http://localhost:8000"
echo "  Cliente: cliente1 / cliente123     Admin: admin / admin123"
echo "  (Ctrl+C para detener)"
echo "=============================================================="
python manage.py runserver
