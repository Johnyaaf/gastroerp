"""
Cálculos puros de arqueo de caja (08_MODULE_03_CAJA_SPEC.md §F.7) — sin
dependencias de base de datos, para poder testearlos en aislamiento
(02_ARCHITECTURE.md §1.2), mismo criterio que `domain/orders/transitions.py`.

Incremento 1: sin `payments` todavía — `efectivo_esperado` se calcula solo
con fondo inicial + movimientos manuales (ingresos - egresos/retiros). La
fórmula completa (+ pagos en efectivo del turno) se termina de armar en el
Incremento 2, cuando exista `payments`.
"""

from decimal import Decimal

MOVEMENT_TYPES: tuple[str, ...] = ("ingreso", "egreso", "retiro")


def calculate_efectivo_esperado(
    *, fondo_inicial: Decimal, ingresos: Decimal, egresos_y_retiros: Decimal
) -> Decimal:
    return fondo_inicial + ingresos - egresos_y_retiros


def calculate_diferencia(*, efectivo_contado: Decimal, efectivo_esperado: Decimal) -> Decimal:
    return efectivo_contado - efectivo_esperado
