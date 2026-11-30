# ✉️ Verificación por correo electrónico — guía paso a paso

La verificación en 2 pasos (registro e inicio de sesión) ya **no usa SMS**: el código de 6 dígitos se manda **al correo**
con la librería de correo de Django (`django.core.mail`). No hay que instalar nada nuevo.

## Modo desarrollo (por defecto, sin configurar nada)
El correo **no sale**: Django lo imprime en la ventana negra del servidor y, con `DEBUG`, el código también aparece en
pantalla (cuadro amarillo). Sirve para demostrar el flujo sin internet ni cuentas.

## Envío real con Gmail (5 minutos)
1. En tu cuenta de Google activa la **verificación en 2 pasos**: https://myaccount.google.com/security
2. Crea una **contraseña de aplicación** (busca «Contraseñas de aplicaciones» en esa misma página). Te da 16 letras.
3. **Atajo:** ejecuta `bash configurar_correo.sh` (Windows: `configurar_correo.bat`): te pide tu correo y la contraseña de aplicación, crea el `.env` y manda un correo de prueba. Si prefieres hacerlo a mano: copia `.env.ejemplo` con el nombre **`.env`** y llena:
   ```
   EMAIL_HOST_USER=tucuenta@gmail.com
   EMAIL_HOST_PASSWORD=la contraseña de aplicación de 16 letras
   ```
   Con eso basta: al haber usuario y contraseña, el backend SMTP se activa solo (Gmail, puerto 587, TLS).
4. Comprueba la configuración **sin mandar nada**:
   ```
   python manage.py probar_correo --estado
   ```
5. Manda un correo de prueba a tu bandeja:
   ```
   python manage.py probar_correo tucorreo@gmail.com
   ```
   Si falla, el comando te explica **por qué y cómo arreglarlo**. Si funciona verás `Enviado a …` y el correo llega en
   segundos (revisa *spam* la primera vez).
6. Arranca con `correr.bat` / `bash correr.sh`: al iniciar sesión o registrarte, el código llega **a tu correo**.
   Con correo real el código **ya no se muestra en pantalla**.

> Otro proveedor (Outlook, Zoho, el correo de tu escuela…): pon `EMAIL_HOST` y `EMAIL_PORT` en el `.env`
> (Outlook: `smtp.office365.com` y `587`). Puerto 465 → `EMAIL_PORT=465` y `EMAIL_USE_SSL=1`.

## Cómo funciona el flujo
- **Registro:** nombre, usuario, contraseña y **correo** (ya no se pide celular). La cuenta existe pero **no entra** hasta
  escribir el código que llega a ese correo.
- **Inicio de sesión:** contraseña + código enviado al correo confirmado. Entre ambos pasos no hay sesión.
- **Primera vez de una cuenta antigua** (por ejemplo `cliente1`): se le pide **confirmar su correo** (viene escrito el que ya
  tiene; puede cambiarlo) y se le manda un código. A partir de ahí usa el código de inicio de sesión.
- Un correo **ya confirmado no se puede cambiar solo con la contraseña** (ni desde «Mi perfil»). Lo cambia un administrador
  en *Usuarios → Editar*.
- Un correo no puede usarse en dos cuentas; el mensaje de rechazo no revela de quién es.
- Los demás correos de la tienda (recuperación de contraseña) usan la **misma configuración**, así que también saldrán
  de verdad cuando llenes el `.env`.

## Errores comunes (los explica `probar_correo`)
| Síntoma | Causa | Solución |
|---|---|---|
| Rechaza usuario/contraseña | Usaste tu contraseña normal de Gmail | Crea una **contraseña de aplicación** (paso 2) |
| No se pudo conectar | Puerto bloqueado, sin internet o `EMAIL_HOST` mal | Gmail: `smtp.gmail.com` y `587` con TLS; prueba otra red |
| Falló el cifrado | TLS y SSL mezclados | `587` + `EMAIL_USE_TLS=1`, o `465` + `EMAIL_USE_SSL=1` |
| No acepta al remitente | `DEFAULT_FROM_EMAIL` distinto de tu cuenta | Quítalo (se usa tu cuenta) o pon el mismo correo |
| «Se envió» pero no llega | Cayó en *spam* o el buzón está lleno | Revisa spam; el estado real lo ves en tu cuenta de envío |

Cada fallo de envío queda en la bitácora de seguridad (`/django-admin/` → *Eventos de seguridad*) como `correo_error`
con su causa, **sin contraseñas ni códigos**.
