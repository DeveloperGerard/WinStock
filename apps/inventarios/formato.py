"""Formato de cantidades para mostrar al usuario (pantallas, mensajes, correos y push).

Regla de WinStock:
  - miles separados con un espacio:            1 000
  - decimales con coma, solo si los hay (2):   1 000,20   ·   17,50
  - números enteros sin decimales:             2 000 (no "2000.00")

Es la misma regla que usa el filtro de plantillas ``floatformat:"-2g"`` con el
idioma es-cl (espacio no separable entre miles y coma decimal).
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Espacio no separable: el número nunca se corta en dos líneas.
SEPARADOR_MILES = " "
SEPARADOR_DECIMAL = ","


def cantidad(valor, decimales=2):
    """Devuelve ``valor`` con el formato de WinStock (ver arriba)."""
    if valor is None or valor == "":
        return ""
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return str(valor)

    paso = Decimal(1).scaleb(-decimales)
    numero = numero.quantize(paso, rounding=ROUND_HALF_UP)
    signo = "-" if numero < 0 else ""
    entero, _, fraccion = f"{abs(numero):f}".partition(".")

    grupos = []
    while len(entero) > 3:
        grupos.insert(0, entero[-3:])
        entero = entero[:-3]
    grupos.insert(0, entero)
    texto = SEPARADOR_MILES.join(grupos)

    if fraccion and int(fraccion):
        texto += SEPARADOR_DECIMAL + fraccion
    return signo + texto
