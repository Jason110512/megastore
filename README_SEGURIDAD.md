# 🔐 Seguridad de Mega Store · Evaluación U4

Temas del pizarrón y dónde está cada uno:

| Tema a evaluar | Qué se implementó | Dónde |
|---|---|---|
| **Autenticación de usuario** | Usuario y contraseña con hash PBKDF2, política de contraseñas, roles (cliente/admin), mensajes que no revelan si el usuario existe, CSRF, sesión que se rota al entrar (anti-fijación), cookies `HttpOnly` y `SameSite` | `accounts/views.py`, `core/settings.py` |
| **Verificación (correo)** | El registro exige un correo y lo **confirma con un código enviado por correo** (`django.core.mail`) antes de dejar entrar. El correo se muestra enmascarado, no se acepta uno ya usado por otra cuenta y un correo confirmado **no se puede cambiar solo con la contraseña** | `accounts/forms.py`, `accounts/views.py` (`registro_view`, `verificar_view`), `accounts/correo.py` |
| **Autenticación multifactor** | **Dos pasos en cada inicio de sesión:** contraseña + código de 6 dígitos enviado al correo. Entre ambos pasos la persona **no tiene sesión**. Un middleware cierra cualquier atajo (por ejemplo `/django-admin/`) | `accounts/seguridad.py`, `accounts/middleware.py` (`DosPasosMiddleware`) |
| **Session timeout** | Cierre por **15 min de inactividad** (aviso en pantalla 60 s antes con «Seguir conectado») y duración máxima de 8 h. **Lo decide el servidor**; el navegador solo avisa | `accounts/middleware.py` (`InactividadMiddleware`), `static/js/sesion.js` |
| **Account lockout** | **5 contraseñas fallidas** (por usuario) en 15 min → **bloqueo de 15 min**; ni la contraseña correcta entra mientras dure. También por IP (25 fallos). Avisa cuántos intentos quedan, se desbloquea solo o con `manage.py desbloquear` / admin | `accounts/seguridad.py`, `accounts/management/commands/desbloquear.py` |

Además: **bitácora de seguridad** (`/django-admin/` → «Eventos de seguridad»): inicios de sesión, fallos, bloqueos, códigos enviados, sesiones expiradas. Nunca guarda contraseñas ni códigos.

## Cómo probarlo (5 minutos)

1. Arranca (`correr.bat` / `bash correr.sh`) y abre http://localhost:8000/accounts/login/
2. **Autenticación + Verificación:** entra con `cliente1` / `cliente123`. Por ser la primera vez te pide **confirmar tu correo** (puedes dejar el que trae o escribir otro). **El código aparece en pantalla** (MODO DESARROLLO) y también en la ventana del servidor, donde se imprime el correo. Escríbelo.
3. **Multifactor:** cierra sesión y vuelve a entrar: ahora te pide el código directamente. Prueba uno incorrecto (descuenta intentos; con 5 se invalida el código).
4. **Registro con correo:** `/accounts/registro/` pide correo y no deja entrar hasta confirmarlo con el código.
5. **Account lockout:** en el login pon 5 veces una contraseña mala para `admin`. Verás «Te quedan N intentos» y luego el bloqueo de 15 min (ni la contraseña correcta entra). Para desbloquear: `python manage.py desbloquear admin`.
6. **Session timeout:** para no esperar 15 minutos, arranca con tiempos cortos:
   - Windows: `set SESSION_IDLE_TIMEOUT=60` y `set SESSION_IDLE_WARNING=20` y luego `correr.bat`
   - Linux/Mac: `SESSION_IDLE_TIMEOUT=60 SESSION_IDLE_WARNING=20 bash correr.sh`

   Inicia sesión y no toques nada: a los 40 s sale el aviso con cuenta regresiva; «Seguir conectado» renueva; si no respondes, vuelve al login con el motivo.
7. **Bitácora:** entra con `admin` (con su código) y abre http://localhost:8000/django-admin/ → *Eventos de seguridad*.

## Correo real (Gmail u otro SMTP)

> **Guía paso a paso (con comando de prueba y solución de errores): `README_CORREO.md`.**

Por defecto funciona en **modo desarrollo**: no sale ningún correo, el código se muestra en pantalla y el mensaje se imprime en la consola. Para enviar correos de verdad basta llenar el archivo `.env` (copia de `.env.ejemplo`):

```
EMAIL_HOST_USER=tucuenta@gmail.com
EMAIL_HOST_PASSWORD=contraseña-de-aplicación-de-16-letras
```
Con eso el backend SMTP se activa solo y **el código ya no se muestra en pantalla**. Comprueba con `python manage.py probar_correo tucorreo@gmail.com`.

## Reglas y cómo cambiarlas

| Regla | Valor | Cómo cambiarla |
|---|---|---|
| Vida del código | 5 min, un solo uso, 5 intentos | `CODIGO_TTL`, `CODIGO_MAX_INTENTOS` (settings) |
| Espera entre códigos | 5 s en desarrollo, 30 s con correo real | variable `CODIGO_RESEND_SECONDS` |
| Límite de correos | 5/hora por usuario, 5 por dirección, 20 por IP | `CODIGO_MAX_POR_HORA_*` |
| Bloqueo | 5 fallos / 15 min → 15 min | `LOGIN_MAX_FALLOS`, `LOGIN_LOCK_WINDOW` |
| Inactividad | 900 s, aviso 60 s | `SESSION_IDLE_TIMEOUT`, `SESSION_IDLE_WARNING` |
| Duración máxima | 28 800 s (8 h) | `SESSION_ABSOLUTE_TIMEOUT` |
| Apagar el código por correo | — | `EMAIL_2FA=0` |

Producción: define `SECRET_KEY` propia (también protege los códigos) y `SECURE_COOKIES=1` si usas HTTPS.

## Cómo está construido (para explicarlo)

- **El código nunca se guarda:** solo un HMAC-SHA256 con sal y la `SECRET_KEY`; se compara en tiempo constante.
- **Sin sesión entre pasos:** al acertar la contraseña solo se guarda un «pase» de 10 min; la sesión real se crea al acertar el código.
- **Defensa en profundidad:** `DosPasosMiddleware` invalida cualquier sesión que no haya completado el 2.º paso (login de `/django-admin/`, sesiones viejas…).
- **El chatbot** nunca acepta un código de verificación: lo detecta, avisa y no lo guarda en el historial.
- **Pruebas:** `python manage.py test accounts chatbot` → 132 pruebas (códigos, bloqueo, flujos de login y registro, middleware, timeout, bitácora, errores de SMTP simulados).

## Límites (honestidad)

- El envío con un servidor SMTP real **no se pudo probar** en el desarrollo (sin internet ni credenciales); se probó con el buzón de pruebas de Django y con errores de SMTP simulados. Valídalo en tu equipo con `python manage.py probar_correo`.
- No hay «recordar este dispositivo» ni códigos de respaldo. Cambiar un correo ya confirmado requiere a un administrador.
- El correo como segundo factor es tan seguro como el buzón: si alguien controla el correo, controla el código. Mejora natural: app autenticadora (TOTP) y códigos de respaldo.
- El correo es un dato personal: inclúyelo en tu aviso de privacidad.
