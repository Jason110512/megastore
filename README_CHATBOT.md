# 🤖 Mega — Asistente virtual de Mega Store

Chatbot para tu tienda Django. Aparece como botón flotante en todas las páginas (catálogo, panel admin,
login, registro, recuperación de contraseña).

## Instalación (3 pasos)

1. **Copia el contenido de esta carpeta (`megastore_update/`) sobre tu proyecto**, aceptando reemplazar archivos.
   Los archivos de tu actualización (`store/views.py` y las plantillas) vienen incluidos, ya con el chat añadido.
2. **Desde la carpeta de tu proyecto (donde está `manage.py`) ejecuta:**
   ```bash
   python instalar_chatbot.py
   ```
   Registra la app en `core/settings.py` (y aplica el arreglo del mapa), agrega la ruta en `core/urls.py`, pone el widget en las páginas que
   aún no lo tengan y un script mínimo en `<head>` que aplica el modo nocturno guardado sin parpadeo. **No pisa tus cambios**: es seguro correrlo varias veces y deja copias en
   `backup_antes_chatbot_<fecha>/`.
3. **Arranca:** `python manage.py runserver` y abre http://localhost:8000

No hay dependencias nuevas ni migraciones. En producción con WhiteNoise ejecuta además `python manage.py collectstatic`.
Pruebas (47): `python manage.py test chatbot -v 2`

> Si el instalador no puede editar algún archivo te lo dice y deja el original intacto. A mano son 3 cosas:
> `'chatbot'` en `INSTALLED_APPS`, `path('chatbot/', include('chatbot.urls'))` en `core/urls.py`, y
> `{% include 'chatbot/widget.html' %}` antes de `</body>` en las plantillas.

## Qué sabe hacer

| Tema | Ejemplos |
|---|---|
| Productos (datos en vivo de la BD) | «¿cuánto cuesta el iPhone?», «tienen audífonos sony», «y el smartwatch?», «qué colores tiene…» |
| Recomendar / filtrar | «algo de menos de 700», «entre 500 y 900», «lo más barato», «recomiéndame algo», «ropa» |
| Comparar | «compara el smartwatch y los audífonos» |
| Carrito (acciones reales) | «agrega 2 audífonos», «agrégalo», «quita el sony», «vaciar carrito» (pide confirmación) |
| Pedidos y facturas (solo los del usuario) | «mis pedidos», «orden #12», «mis facturas» |
| Tienda | envío ($100), métodos de pago, sucursales, horarios, «¿están abiertos ahora?» |
| Cuenta | registro, login, recuperar contraseña, perfil |
| Admin (rol admin **o** sesión `es_admin`) | «resumen de ventas», «pedidos pendientes», «stock bajo», «clientes registrados» |

Entiende contexto («el segundo», «ese», «y los audífonos?», «sí») y tolera errores («audifnos», «aifon», «q onda kiero…»).

## Adaptado a tu actualización

- **Admin por sesión (`es_admin`)**: igual que tu panel, el bot reconoce al admin aunque no sea un usuario Django.
- **Página de detalle**: las tarjetas de producto muestran un botón «Detalle» si existe la URL `detalle_producto`.
- **Perfil**: «mi perfil» enlaza a la URL `perfil` si existe.
- **Colores y tallas**: si el modelo `Producto` tiene `get_colores()` / `get_tallas()`, el bot los menciona.
- Si alguna de esas URLs/métodos no existe en tu proyecto, el bot simplemente lo omite (nunca da error).

## Por qué no se rompe

- Nunca se queda sin respuesta: si no entiende ofrece botones y, a la 2ª vez, el teléfono de una sucursal.
- Fallos de BD, caché o sesión corrupta → mensaje amable y se recupera solo. Límite de 20 mensajes/min.
- Entradas hostiles (HTML, SQL, 5000 caracteres, emojis, JSON inválido) probadas; el widget no usa `innerHTML` (sin XSS).
- Si alguien escribe un número de tarjeta, el bot avisa y **no lo guarda**. Cada usuario solo ve sus propias órdenes.
- No inventa políticas: tiempos de entrega, devoluciones, garantías y RFC no están definidos en el sistema, así que
  el bot lo dice y deriva a sucursal. Cuando las definas, se editan en `chatbot/engine.py` (métodos `p_*`).

## Panel de accesibilidad (botón morado, junto al chat)

Aparece en **todas** las páginas (incluidos login y registro). Las preferencias se guardan en el navegador y se
aplican en cada página. Se cierra con **Esc** y es 100 % operable con teclado.

| Control | Tipo | Rango |
|---|---|---|
| Tamaño del texto | **escalable** (deslizador) | 100 % → 200 %, de 10 en 10 |
| Contraste | **escalable** (deslizador) | 100 % → 200 %: alto contraste real |
| Tamaño del cursor | **escalable** (deslizador) | Normal, 32, 48, 64, 80 y 96 px |
| Velocidad de lectura | **escalable** (deslizador) | 50 % → 200 % |
| Modo nocturno | activar / desactivar | tema oscuro «ciruela y rosa vivo» |
| Escala de grises | activar / desactivar | |
| Guía de lectura | activar / desactivar | franja que sigue al mouse y, al leer en voz alta, al párrafo que se lee |
| **Leer en voz alta** | activar / desactivar | **lee la página automáticamente**, párrafo por párrafo, y lee las respuestas del chat |
| Leer lo que señalo | activar / desactivar | lee botones, enlaces y textos al pasar el mouse o con Tab |

**Lectura en voz alta.** Usa la voz en español (es-MX, o la española que tenga el equipo) del propio navegador.
Con ella activa: se lee sola al abrir cada página (empieza por el título), resalta el párrafo que se está leyendo,
y aparece una barra con anterior / pausa / siguiente / detener. **Esc** la detiene.
Nota: algunos navegadores solo dejan hablar después de un clic o tecla; en ese caso la barra dice «Toca la pantalla
para escuchar» y empieza al primer toque. Funciona mejor en Chrome y Edge; necesita una voz en español instalada.

**Contraste (alto contraste real).** No es un filtro de imagen: al subir el nivel, el texto se acerca a negro (o a blanco
en modo nocturno) hasta cumplir 7:1, los fondos se mantienen limpios, las tarjetas, campos y botones ganan un **borde
visible**, los botones de color se profundizan para que su texto se lea y los enlaces se subrayan. Así no se pierde la
estructura de la página. Medido en 4 pantallas: textos bajo el mínimo 4.5:1 pasan de 89 de 131 a 3 en el nivel máximo.

**Modo nocturno.** No es una inversión de colores: es un tema oscuro con la paleta de la marca (fondo ciruela
`#1f1024`, tarjetas `#2d1733`, menú y barras en rosa vivo, botones `#d61f69`, texto `#fdf2f8`/`#dcbfe0`). Se adapta solo
a cualquier página y asegura contraste mínimo 4.5:1 (probado: 0 textos con bajo contraste en todas las pantallas).

**Login con dos temas.** `templates/accounts/login.html` conserva el diseño oscuro original para el modo nocturno y
trae un **diseño claro nuevo** para el modo normal. El tema se elige solo, sin parpadeo, según la preferencia guardada.

«Restablecer todo» devuelve todo a la normalidad. Con el texto al 150 % o más, el chat y el panel pasan a pantalla completa.
Archivos: `static/js/accesibilidad.js` y `static/css/accesibilidad.css` (se cargan desde `templates/chatbot/widget.html`).

## Accesibilidad del chat (escalado)

El widget usa unidades relativas (`rem`/`em`), por lo que **crece con el tamaño de letra del navegador y con el zoom**.
Probado en Chrome con letra al 200 % y 300 %, y con zoom al 200 % y 400 %: nada se corta, los botones y el campo de
escribir siguen visibles, y en espacios pequeños el chat pasa a pantalla completa. Botones táctiles ≥ 2.25 rem,
foco visible con teclado (Tab / Esc), y respeta «reducir movimiento».

## IA opcional

```bash
export ANTHROPIC_API_KEY="sk-ant-..."          # Windows: set ANTHROPIC_API_KEY=...
```
Solo responde la charla abierta que el motor local no entiende; precios, stock, carrito y pedidos siempre salen de
tu BD. Si la API falla, el bot sigue con su motor local.

## Cómo extenderlo

`chatbot/intents.py` (frases) · `chatbot/engine.py` (respuestas) · `chatbot/knowledge.py` (sucursales, envío, pagos) ·
`chatbot/catalog.py` (sinónimos de productos) · `static/css/chatbot.css` (colores `--mgb-*`).
