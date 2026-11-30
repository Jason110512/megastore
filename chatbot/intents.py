"""Intenciones del bot (en español, ya normalizado: sin acentos y en minúsculas).

Cada intención es una lista de frases con peso. Una frase termina en `~` si
acepta cualquier terminación (agreg~ -> agrega, agregar, agrégame...).
Si no se indica, el peso de una frase es su número de palabras: así
"cuanto cuesta el envio" (4) gana a "cuanto cuesta" (2).
"""
import re

_RAW = {}


def _i(name, *phrases):
    _RAW[name] = list(phrases)


# ── Sociales ───────────────────────────────────────────────────────────
_i('greeting', 'hola', 'buenas', 'buenos dias', 'buen dia', 'buenas tardes', 'buenas noches',
   'hey', 'ey', 'que tal', 'saludos', 'hello', 'hi', 'que onda', 'que hubo', 'buen dia')
_i('farewell', 'adios', 'bye', 'chao', 'chau', 'hasta luego', 'hasta pronto', 'nos vemos',
   'me voy', 'eso es todo', ('es todo', 2), 'ya es todo', 'nada mas', 'hasta manana', 'que descanses')
_i('thanks', 'gracias', 'muchas gracias', 'mil gracias', 'te lo agradezco', 'agradezco',
   'muy amable', 'thank you', 'te agradezco')
_i('help', 'ayuda', 'ayudame', 'auxilio', 'que puedes hacer', 'que sabes hacer', 'que haces',
   'como funcionas', 'en que me ayudas', 'en que puedes ayudarme', 'opciones', 'menu',
   'que ofreces', 'para que sirves', 'como me ayudas', 'como me puedes ayudar', 'necesito ayuda')
_i('identity', 'quien eres', 'que eres', 'como te llamas', 'tu nombre', 'eres un bot', 'eres bot',
   'eres robot', 'eres humano', 'eres una persona', 'eres real', 'eres ia', 'eres una ia',
   'eres chatgpt', 'con quien hablo', 'quien me atiende', 'quien eres tu')
_i('smalltalk', 'como estas', 'como andas', 'como te va', 'que cuentas', 'como te sientes',
   'que haces', 'que hay de nuevo', 'todo bien', 'como amaneciste', 'me aburro', 'estoy aburrido')
_i('joke', 'chiste', 'cuentame un chiste', 'algo gracioso', 'hazme reir', 'cuenta un chiste')
_i('compliment', 'eres genial', 'eres muy bueno', 'que bueno eres', 'te quiero', 'te amo',
   'eres el mejor', 'eres util', 'buen bot', 'me caes bien', 'eres increible', 'eres muy util')
_i('time', 'que hora es', 'que dia es', 'que fecha es', 'fecha de hoy', 'hora actual', 'dia de hoy',
   'me dices la hora', 'que dia es hoy', 'la hora', 'dime la hora', 'que horas son', 'hora es')
_i('insult', 'idiota', 'estupido', 'imbecil', 'tonto', 'inutil', 'pendejo', 'mierda',
   'basura de bot', 'bot tonto', 'no sirves', 'eres malo', 'eres un asco')
_i('offtopic', 'clima', 'va a llover', 'noticias', 'futbol', 'partido', 'politica', 'presidente',
   'tarea', 'ecuacion', 'matematicas', 'receta', 'pelicula', 'cancion', 'programar',
   'horoscopo', 'capital de', 'quien gano', 'traduce', 'traducir')
_i('crisis', 'quiero morir', 'quiero morirme', 'suicid~', 'matarme', 'no quiero vivir',
   'acabar con mi vida', 'hacerme dano', 'lastimarme', 'ya no puedo mas', 'quitarme la vida')
_i('complaint', 'queja', 'quejas', 'molesto', 'enojado', 'enojada', 'pesimo', 'pesima',
   'horrible', 'malisimo', 'estafa', 'fraude', 'no sirve', 'mal servicio', 'servicio malo',
   'pesimo servicio', 'inconforme', 'decepcionado', 'decepcion', 'frustrado', 'harto',
   'nadie me ayuda', 'no me han respondido', 'me quede esperando', 'reclamar', 'reclamacion')

# ── Tienda: políticas / información ────────────────────────────────────
_i('locations', ('sucursal~', 2), 'ubicacion~', 'donde estan', 'donde queda', 'donde se ubican',
   'direccion de la tienda', 'direccion de la sucursal', 'cual es su direccion', 'su direccion',
   'tienda fisica', 'tiendas', 'como llegar', 'mapa', 'donde puedo ir', 'donde los encuentro',
   'donde estan ubicados', 'donde los puedo visitar', 'visitarlos', 'visitar la tienda')
_i('hours', 'horario~', 'a que hora abren', 'a que hora cierran', 'hasta que hora', 'abren', 'cierran',
   'abierto', 'abiertos', 'estan abiertos', 'cerrado', 'cerrados', 'atienden', 'hora de atencion',
   'horas de atencion', 'cuando abren', 'cuando cierran', 'abren domingo', 'abren sabado')
_i('shipping_cost', 'costo de envio', 'cuanto cuesta el envio', 'cuanto cobran de envio', 'envio gratis',
   'gastos de envio', 'precio del envio', 'flete', 'cuanto es el envio', 'tarifa de envio',
   'cobran envio', 'tiene costo el envio', 'costo envio', 'cuanto cuesta enviar', 'envio',
   'envios', 'envio cuesta', 'cuanto cobran por el envio')
_i('delivery_time', 'cuanto tarda', 'cuanto tardan', 'tiempo de entrega', 'cuando llega', 'cuando llegan',
   'dias de entrega', 'tarda en llegar', 'tardan en llegar', 'en cuanto tiempo', 'cuanto demora',
   'entrega rapida', 'llega rapido', 'entrega a domicilio', 'envian a', 'hacen envios', 'mandan a',
   'cobertura', 'entregan', 'a domicilio', 'cuando me llega', ('cuando llega mi pedido', 5),
   ('cuanto tarda mi pedido', 5), ('cuanto tarda el envio', 5), ('cuanto tarda en llegar mi pedido', 6), 'fecha de entrega', 'tiempo de envio')
_i('payment', 'metodo~ de pago', 'formas de pago', 'como pago', 'como puedo pagar', 'aceptan tarjeta',
   'aceptan', 'tarjeta', 'tarjetas', 'transferencia', 'efectivo', 'pago', 'paypal', 'oxxo',
   'meses sin intereses', 'msi', 'mercado pago', 'debito', 'credito', 'contra entrega',
   'deposito', 'con que puedo pagar', 'puedo pagar con')
_i('security', 'es seguro', 'seguridad', 'confiable', 'datos personales', 'privacidad', 'es confiable',
   'puedo confiar', 'mis datos', 'datos de mi tarjeta', 'protegen mis datos')
_i('invoice', 'factura~', 'facturar', 'comprobante~', 'recibo', 'ticket', 'rfc', 'mis facturas',
   'nota de compra', 'facturacion', 'mi factura')
_i('order_status', 'mis ordenes', 'mis pedidos', 'mi orden', 'mi pedido', 'estado de mi pedido',
   'estado de mi orden', 'donde esta mi pedido', 'donde esta mi orden', 'rastrear', 'rastreo',
   'seguimiento', 'ya aprobaron', 'ya llego', 'historial de compras',
   'historial', 'mis compras', 'orden', 'ordenes', 'pedido', 'pedidos', 'numero de orden',
   'ultimo pedido', 'mi ultima compra', 'estatus', 'estado del pedido', 'estado de la orden')
_i('cancel_order', 'cancelar pedido', 'cancelar mi pedido', 'cancelar orden', 'cancelar mi orden',
   'cancelar compra', 'cancelar mi compra', 'ya no quiero mi pedido', 'me arrepenti',
   'anular pedido', 'quiero cancelar', 'cancelacion', 'cancelar el pedido', 'cancelar la orden')
_i('returns', 'devolucion~', 'devolver', 'reembolso~', 'garantia~', 'cambio de producto',
   'cambiar producto', 'producto defectuoso', 'defectuoso', 'llego danado', 'llego roto', 'esta roto',
   'no funciona', 'me llego mal', 'regresar producto', 'politica de devolucion', 'retorno',
   'reclamo', 'falla', 'viene fallado', 'quiero devolver')
_i('session_help', 'se cerro mi sesion', 'sesion expirada', 'sesion caducada', 'por que se cierra mi sesion', 'tiempo de sesion',
   'inactividad', 'me saco de mi cuenta', 'session timeout', 'me desconecto', 'se cierra sola mi sesion', 'cuanto dura mi sesion')
_i('lockout_help', 'cuenta bloqueada', 'mi cuenta esta bloqueada', 'me bloquearon', 'demasiados intentos', 'bloqueo temporal',
   'desbloquear cuenta', 'desbloquear', 'me bloquearon la cuenta', 'account lockout', 'intentos fallidos')
_i('codigo_help', 'no me llega el codigo', 'no llega el codigo', 'no me llego el codigo', 'no recibi el codigo', 'codigo sms', 'codigo de verificacion',
   'verificacion en 2 pasos', 'doble factor', 'autenticacion', 'reenviar codigo', 'no me llega el sms', 'no me llegan los mensajes',
   'no me llega el correo', 'no llego el correo', 'no recibi el correo', 'codigo por correo', 'cambiar mi correo', 'cambiar correo',
   'cambiar mi celular', 'cambiar celular', 'cambiar mi numero', 'cambiar mi telefono', 'sms')
_i('contact', 'hablar con una persona', 'hablar con alguien', 'persona real', 'agente', 'asesor',
   'humano', 'atencion a cliente', 'servicio al cliente', 'contacto', 'contactar',
   'numero de telefono', 'telefono de contacto', 'su telefono', 'llamar', 'whatsapp', 'correo de contacto',
   'soporte', 'comunicarme', 'hablar con un humano', 'hablar con un asesor', 'quiero hablar con alguien',
   'cual es su telefono', 'a que telefono', 'llamarles', 'su numero', 'numero de la tienda')

# ── Cuenta ─────────────────────────────────────────────────────────────
_i('register', 'registrarme', 'registrar', 'registro', 'crear cuenta', 'crear una cuenta', 'abrir cuenta',
   'nueva cuenta', 'darme de alta', 'dar de alta', 'unirme', 'inscribirme', 'no tengo cuenta',
   'sign up', 'crear mi cuenta', 'como me registro')
_i('login', 'iniciar sesion', 'inicio de sesion', 'login', 'entrar', 'acceder', 'ingresar',
   'no puedo entrar', 'no puedo iniciar', 'no me deja entrar', 'mi cuenta', 'loguear', 'logearme',
   'usuario y contrasena', 'como entro', 'como inicio sesion')
_i('password', 'contrasena~', 'password', 'clave', 'olvide', 'recuperar', 'restablecer', 'resetear',
   'cambiar contrasena', 'cambiar mi contrasena', 'no recuerdo mi contrasena', 'perdi mi contrasena')
_i('logout', 'cerrar sesion', 'salir de mi cuenta', 'logout', 'desconectarme', 'cerrar mi sesion')
_i('profile', 'mi perfil', 'cambiar mis datos', 'actualizar mis datos', 'cambiar correo', 'cambiar nombre',
   'cambiar mi nombre', 'editar perfil', 'cambiar usuario', 'cambiar mi correo', 'actualizar perfil')

# ── Catálogo y recomendaciones ─────────────────────────────────────────
_i('catalog', 'que venden', 'que tienen', 'que productos', 'productos', 'catalogo', 'que hay',
   'que manejan', 'que ofrecen', 'mostrar productos', 'ver productos', 'que articulos', 'articulos',
   'todo lo que tienen', 'ver todo', 'seguir comprando', 'seguir viendo', 'ver otros productos',
   'otros productos', 'mas productos', 'que mas tienen', 'que mas venden', 'que mas hay')
_i('categories', 'categoria~', 'secciones', 'departamentos', 'tipos de productos',
   'que tipo de productos', 'que clases', 'por categoria')
_i('recommend', 'recomienda~', 'recomendacion~', 'recomiendas', 'sugerencia~', 'sugieres', 'sugiere',
   'que me conviene', 'cual me conviene', 'cual es el mejor', 'cual compro', 'que compro', 'regalo',
   'aconsejas', 'mejor producto', 'lo mejor', 'mejor calificado', 'mejor valorado', 'mas vendido',
   'mas popular', 'lo mas vendido', 'top', 'destacado~', 'novedad~', 'que me recomiendas',
   'recomiendame algo', 'sorprendeme', 'mejores productos', 'los mejores')
_i('cheap', 'barato~', 'economico~', 'oferta~', 'descuento~', 'promocion~', 'promo~', 'rebaja~',
   'mas barato~', 'menos caro', 'menor precio', 'precio bajo', 'accesible', 'liquidacion', 'outlet', 'gangas')
_i('premium', 'mas caro', 'premium', 'gama alta', 'lujo', 'mas costoso', 'lo mas caro', 'mayor precio')
_i('similar', 'similares', 'parecidos', 'alternativa~', 'algo parecido', 'algo similar', 'otros como',
   'opciones similares', 'ver similares', 'otra opcion', 'otras opciones', 'algo asi', 'algo como')
_i('compare', 'compara~', 'comparar', 'comparacion', 'diferencia~', 'diferencias', ('vs', 3), 'versus',
   'cual es mejor', 'que es mejor', 'mejor entre', 'cual es mas')

# ── Producto concreto ──────────────────────────────────────────────────
_i('price', 'cuanto cuesta', 'cuanto cuestan', 'cuanto vale', 'cuanto valen', 'cuanto sale',
   'cuanto salen', 'cual es el precio', 'precio~', 'precios', 'costo', 'a como', 'a cuanto',
   'cuanto es', 'cuanto cobran', 'cuanto me cuesta', 'que precio', 'valor', 'cuanto', 'cuesta')
_i('stock', 'hay', 'tienen', 'tiene', 'disponible~', 'disponibilidad', 'en existencia', 'existencia~',
   'quedan', 'queda', 'stock', 'agotado~', 'agotaron', 'piezas', 'unidades', 'todavia hay', 'aun hay',
   'manejan', 'venden', 'cuantos hay', 'cuantas hay', 'cuantos quedan', 'hay en stock', 'en venta',
   'sin stock', 'se acabo', 'cuantas piezas')
_i('rating', 'estrellas', 'calificacion~', 'opinion~', 'opiniones', 'resena~', 'resenas', 'valoracion~',
   'es bueno', 'es buena', 'vale la pena', 'que tan bueno', 'review~', 'son buenos', 'son buenas')
_i('info', ('color~', 2), ('colores', 2), ('talla~', 2), ('tallas', 2), 'informacion', 'info', 'detalle~', 'detalles', 'caracteristicas', 'especificaciones',
   'descripcion', 'cuentame de', 'hablame de', 'dime de', 'dime sobre', 'mas informacion',
   'muestrame', 'ensename', 'mostrar', 'quiero ver', 'mas detalles', 'dime mas', 'cuentame mas',
   'de que trata', 'que trae', 'que incluye')
_i('search', 'busco', 'buscar', 'busca', 'buscando', 'necesito', 'quiero', 'me interesa',
   'estoy buscando', 'quisiera', 'me gustaria', 'dame', 'ocupo', 'andoy buscando', 'encuentrame',
   'tienes', 'ver')

# ── Carrito y compra ───────────────────────────────────────────────────
_i('cart_add', ('agreg~', 2), 'anad~', 'ponme', ('pon', 2), 'mete', 'meter', 'suma', 'sumar', 'incluye',
   ('me llevo', 3), 'llevo', 'lo llevo', 'lo compro', 'la compro', 'los compro', 'lo quiero',
   'la quiero', 'los quiero', 'al carrito', 'a mi carrito', 'en el carrito', 'agregar otro', 'otro mas',
   'uno mas', 'una mas', 'agregalo', 'agregala', 'anadelo', 'anadela', 'ponlo', 'ponla', 'metelo')
_i('cart_remove', 'quita', 'quitar', 'quitale', 'elimina~', 'eliminar', 'saca', 'sacar', 'borra', 'borrar',
   'remueve', 'remover', 'retira', 'retirar', 'del carrito', 'fuera del carrito', 'quitalo', 'quitala',
   'sacalo', 'sacala', 'eliminalo', 'eliminala')
_i('cart_clear', 'vaciar', 'vacia el carrito', 'vaciame', 'limpia el carrito', 'limpiar carrito',
   'borra todo', 'elimina todo', 'quita todo', 'vaciar carrito', 'vaciar el carrito', 'empezar de nuevo',
   'borrar el carrito', 'limpiar el carrito')
_i('cart_view', 'carrito', 'mi carrito', 'que tengo en el carrito', 'ver carrito', 'ver mi carrito',
   'que llevo', 'mi bolsa', 'mi canasta', 'mi cesta', 'cuanto llevo', 'cuanto debo', 'total de mi compra',
   'mi total', 'cuanto es mi total', 'subtotal', 'que he agregado', 'lo que agregue',
   'resumen de mi compra', 'resumen de mi pedido', 'resumen de mi carrito', 'que hay en mi carrito')
_i('checkout', 'finalizar compra', 'finalizar pedido', 'finalizar mi compra', 'pagar mi pedido',
   'ir a pagar', 'proceder al pago', 'realizar pedido', 'hacer pedido', 'hacer un pedido',
   'hacer una compra', 'como compro', 'como comprar', 'como hago un pedido', 'como ordenar',
   'confirmar compra', 'confirmar pedido', 'checkout', 'comprar', 'ordenar', 'quiero comprar',
   'pasar a pagar', 'terminar compra', 'completar compra', 'pedir', 'como pido', 'como hago mi pedido',
   'como puedo comprar', 'como hago una compra', 'finalizar')

# ── Administración (solo rol admin) ────────────────────────────────────
_i('admin_sales', 'ventas', 'vendido', 'vendimos', 'ingresos', 'cuanto hemos vendido', 'total de ventas',
   'ganancias', 'recaudado', 'facturacion total', 'cuanto vendimos', 'resumen de ventas', 'reporte de ventas')
_i('admin_pending', 'pedidos pendientes', 'ordenes pendientes', 'por aprobar', 'pendientes',
   'sin aprobar', 'que pedidos faltan', 'pedidos por aprobar', 'ordenes por aprobar')
_i('admin_lowstock', 'stock bajo', 'poco stock', 'poco inventario', 'por agotarse', 'pocas piezas',
   'productos agotados', 'agotados', 'inventario bajo', 'reabastecer', 'surtir', 'bajo inventario',
   'productos por agotarse', 'que se esta acabando')
_i('admin_summary', 'resumen del negocio', 'resumen de la tienda', 'dashboard', 'estadisticas', 'metricas',
   'como va la tienda', 'como vamos', 'como va el negocio', 'resumen general', 'reporte general')
_i('admin_customers', 'cuantos clientes', 'clientes registrados', 'total de clientes', 'cuantos usuarios',
   'usuarios registrados', 'numero de clientes')


# ── Compilación ────────────────────────────────────────────────────────
def _compile(phrase):
    parts = []
    for w in phrase.split():
        if w.endswith('~'):
            parts.append(re.escape(w[:-1]) + r'\w*')
        else:
            parts.append(re.escape(w))
    return re.compile(r'\b' + r'\s+'.join(parts) + r'\b')


INTENTS = {}          # nombre -> [(regex, peso)]
VOCAB = set()         # palabras ≥5 letras para autocorrección
ALL_WORDS = set()     # todas las palabras de intención (para ignorarlas al buscar productos)

for _name, _phrases in _RAW.items():
    _rules = []
    for _p in _phrases:
        _phrase, _w = (_p if isinstance(_p, tuple) else (_p, None))
        _wc = len(_phrase.split())
        _rules.append((_compile(_phrase), float(_w if _w is not None else _wc)))
        for _word in _phrase.split():
            _root = _word.rstrip('~')
            ALL_WORDS.add(_root)
            if not _word.endswith('~') and len(_word) >= 5:
                VOCAB.add(_word)
    INTENTS[_name] = _rules

VOCAB_LIST = sorted(VOCAB)


def score_intents(text):
    """Lista [(intención, puntaje)] ordenada de mayor a menor (solo puntaje > 0)."""
    out = []
    for name, rules in INTENTS.items():
        s = sum(w for rx, w in rules if rx.search(text))
        if s > 0:
            out.append((name, s))
    out.sort(key=lambda x: -x[1])
    return out
