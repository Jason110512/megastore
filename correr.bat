@echo off
chcp 65001 >nul
rem Mega Store - arranque de un solo paso (Windows). No necesita PostgreSQL: usa SQLite.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Instala Python 3.10 o superior desde python.org y marca la casilla Add Python to PATH.
  pause
  exit /b 1
)
if not exist venv\Scripts\activate.bat (
  echo Creando entorno virtual...
  if exist venv rmdir /s /q venv
  python -m venv venv
)
call venv\Scripts\activate.bat
echo Instalando dependencias, solo tarda la primera vez...
pip install -q -r requirements.txt
if errorlevel 1 (
  echo No se pudieron instalar las dependencias. Revisa tu conexion a internet.
  pause
  exit /b 1
)
set USE_SQLITE=1
python manage.py migrate --noinput
python setup_data.py
echo.
echo ==============================================================
echo   Abre en tu navegador:  http://localhost:8000
echo   Cliente: cliente1 / cliente123     Admin: admin / admin123
echo   Ctrl+C para detener
echo ==============================================================
python manage.py runserver
pause
