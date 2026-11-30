@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Configurar correo de Mega Store (Gmail) ===
echo Necesitas una "contrasena de aplicacion" de 16 letras (NO tu contrasena normal):
echo   https://myaccount.google.com/security  -^>  Verificacion en 2 pasos  -^>  Contrasenas de aplicaciones
echo.
set /p USUARIO=Tu correo de Gmail (el que ENVIARA los codigos): 
set /p CLAVE=Contrasena de aplicacion (16 letras, sin espacios): 
if exist .env copy /y .env .env.respaldo >nul
(echo EMAIL_HOST_USER=%USUARIO%)> .env
(echo EMAIL_HOST_PASSWORD=%CLAVE%)>> .env
echo Listo: se creo el archivo .env (privado).
if exist venv\Scripts\activate.bat call venv\Scripts\activate.bat
set USE_SQLITE=1
set /p DEST=Correo donde quieres recibir la prueba: 
python manage.py probar_correo %DEST%
pause
