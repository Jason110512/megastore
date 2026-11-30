"""Lector mínimo de un archivo .env (sin dependencias). Las variables YA definidas en el entorno tienen prioridad."""
import os


def cargar_env(ruta):
    """Carga KEY=valor desde `ruta` si existe. Ignora comentarios (#) y líneas vacías; acepta `export KEY=valor` y comillas.
    Devuelve cuántas variables se definieron."""
    try:
        with open(ruta, encoding='utf-8-sig') as f:
            lineas = f.read().splitlines()
    except OSError:
        return 0
    n = 0
    for linea in lineas:
        linea = linea.strip()
        if not linea or linea.startswith('#') or '=' not in linea:
            continue
        if linea.startswith('export '):
            linea = linea[7:].lstrip()
        clave, valor = linea.split('=', 1)
        clave, valor = clave.strip(), valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in '"\'':
            valor = valor[1:-1]
        elif ' #' in valor:                                   # comentario al final de la línea
            valor = valor.split(' #', 1)[0].rstrip()
        if clave and clave not in os.environ:
            os.environ[clave] = valor
            n += 1
    return n
