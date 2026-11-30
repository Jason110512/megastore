"""Hechos del negocio, tomados del propio proyecto Mega Store.

Regla de oro: el bot NO inventa políticas. Lo que el sistema no define
(devoluciones, garantías, tiempos de entrega, RFC, etc.) se dice con
honestidad y se deriva a una sucursal.
"""
from datetime import time

NOMBRE_TIENDA = 'Mega Store'
NOMBRE_BOT = 'Mega'

# store/views.py::envio y Orden.costo_envio usan 100 fijo.
COSTO_ENVIO = 100
# Producto.pocas_piezas() considera "pocas" cuando stock < 10.
UMBRAL_POCAS_PIEZAS = 10

METODOS_PAGO = ['Tarjeta de Crédito', 'Transferencia', 'Efectivo']

# Orden.ESTADOS (store/models.py)
ESTADOS_ORDEN = {
    'pendiente': ('Pendiente', 'Recibimos tu pedido y está en espera de que el equipo lo apruebe.'),
    'aprobado': ('Aprobado', 'Tu pedido ya fue aprobado por el equipo.'),
    'enviado': ('Enviado', 'Tu pedido ya fue enviado y va en camino.'),
    'entregado': ('Entregado', 'Tu pedido figura como entregado.'),
    'cancelado': ('Cancelado', 'Este pedido fue cancelado.'),
}

# templates/store/ubicaciones.html — Lunes=0 ... Domingo=6
SUCURSALES = [
    {
        'key': 'centro',
        'nombre': 'Mega Store Centro',
        'direccion': 'Calle Principal #123, Centro, Ciudad de México, CP 06000',
        'tel': '(55) 1234-5678',
        'horario': 'Lun–Vie 9:00–19:00 | Sáb 10:00–17:00',
        'horas': {**{d: (time(9), time(19)) for d in range(5)}, 5: (time(10), time(17))},
        'lat': 19.4326, 'lon': -99.1332,
    },
    {
        'key': 'norte',
        'nombre': 'Mega Store Norte',
        'direccion': 'Avenida Norte #456, Col. Industrial, Ciudad de México, CP 07000',
        'tel': '(55) 9876-5432',
        'horario': 'Lun–Vie 9:00–20:00 | Sáb 10:00–18:00',
        'horas': {**{d: (time(9), time(20)) for d in range(5)}, 5: (time(10), time(18))},
        'lat': 19.4800, 'lon': -99.1200,
    },
    {
        'key': 'sur',
        'nombre': 'Mega Store Sur',
        'direccion': 'Blvd. Sur #789, Col. Pedregal, Ciudad de México, CP 04500',
        'tel': '(55) 5555-0000',
        'horario': 'Lun–Dom 10:00–20:00',
        'horas': {d: (time(10), time(20)) for d in range(7)},
        'lat': 19.3500, 'lon': -99.1700,
    },
]

DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def mapa_url(s):
    return f"https://www.openstreetmap.org/?mlat={s['lat']}&mlon={s['lon']}#map=15/{s['lat']}/{s['lon']}"


def estado_apertura(s, now):
    """('abierta'|'cerrada', texto) para una sucursal en el momento `now` (hora local)."""
    rango = s['horas'].get(now.weekday())
    if not rango:
        return False, f"hoy ({DIAS[now.weekday()]}) está cerrada"
    abre, cierra = rango
    t = now.time()
    if abre <= t < cierra:
        return True, f"abierta ahora (cierra a las {cierra.strftime('%H:%M')})"
    if t < abre:
        return False, f"cerrada por ahora (abre hoy a las {abre.strftime('%H:%M')})"
    return False, 'ya cerró por hoy'


def buscar_sucursal(tokens):
    """Sucursal mencionada ('centro'/'norte'/'sur') o None."""
    for s in SUCURSALES:
        if s['key'] in tokens:
            return s
    return None
