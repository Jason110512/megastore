#!/usr/bin/env bash
# Mega Store — configura el envío de correos (Gmail) y lo prueba. Solo te pregunta 2 cosas.
cd "$(dirname "$0")"
echo "=== Configurar correo de Mega Store (Gmail) ==="
echo "Necesitas una «contraseña de aplicación» de 16 letras (NO tu contraseña normal):"
echo "  https://myaccount.google.com/security  →  Verificación en 2 pasos  →  Contraseñas de aplicaciones"
echo
read -r -p "Tu correo de Gmail (el que ENVIARÁ los códigos): " USUARIO
read -r -s -p "Contraseña de aplicación (16 letras; no se ve al escribir): " CLAVE
echo
CLAVE="${CLAVE// /}"
if [ -z "$USUARIO" ] || [ -z "$CLAVE" ]; then echo "Faltan datos. No se cambió nada."; exit 1; fi
if [ ${#CLAVE} -ne 16 ]; then echo "Aviso: una contraseña de aplicación tiene 16 letras y esta tiene ${#CLAVE}. Si falla, créala de nuevo."; fi
[ -f .env ] && cp .env ".env.respaldo" && echo "(Se guardó una copia del .env anterior en .env.respaldo)"
umask 077
cat > .env <<EOT
EMAIL_HOST_USER=$USUARIO
EMAIL_HOST_PASSWORD=$CLAVE
EOT
echo "Listo: se creó el archivo .env (privado)."
PY=python3; [ -f venv/bin/activate ] && source venv/bin/activate && PY=python
export USE_SQLITE=1
echo
read -r -p "Correo donde quieres recibir la prueba [$USUARIO]: " DEST
DEST="${DEST:-$USUARIO}"
$PY manage.py probar_correo "$DEST"
