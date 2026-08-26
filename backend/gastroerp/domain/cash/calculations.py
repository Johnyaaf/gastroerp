"""
Cálculos puros de Caja (08_MODULE_03_CAJA_SPEC.md §F.4, §F.7) — sin
dependencias de base de datos, para poder testearlos en aislamiento
(02_ARCHITECTURE.md §1.2), mismo criterio que `domain/orders/transitions.py`.

`calculate_efectivo_esperado` ahora incluye `pagos_efectivo` (Incremento 2,
§D: "fondo inicial + pagos en efectivo del turno + ingresos manuales -
egresos/retiros") — en el Incremento 1, antes de que `payments` existiera,
este parámetro siempre valía 0 implícitamente; ahora se pasa explícito
desde `application/cash/use_cases.py::close_cash_session`.
"""

from decimal import Decimal

MOVEMENT_TYPES: tuple[str, ...] = ("ingreso", "egreso", "retiro")


def calculate_efectivo_esperado(
    *,
    fondo_inicial: Decimal,
    pagos_efectivo: Decimal,
    ingresos: Decimal,
    egresos_y_retiros: Decimal,
) -> Decimal:
    return fondo_inicial + pagos_efectivo + ingresos - egresos_y_retiros


def calculate_diferencia(*, efectivo_contado: Decimal, efectivo_esperado: Decimal) -> Decimal:
    return efectivo_contado - efectivo_esperado


def calculate_saldo_pendiente(*, total: Decimal, total_pagado: Decimal) -> Decimal:
    """§F.2/§F.3: saldo pendiente de una orden — positivo si falta cobrar,
    negativo si hay un excedente (no debería ser alcanzable en la práctica
    vía `register_payment`, que capa/rechaza para evitarlo, pero
    `close_order` igual lo reporta explícito si aparece)."""
    return total - total_pagado


def calculate_payment_amounts(
    *, es_efectivo: bool, monto_recibido: Decimal, saldo_pendiente: Decimal
) -> tuple[Decimal, Decimal]:
    """§F.4: en efectivo, `monto` se capa al saldo pendiente y el
    excedente es `vuelto`. En cualquier otro medio, `monto = monto_recibido`
    y `vuelto` siempre 0 — el rechazo si `monto_recibido` excede el saldo
    pendiente en un medio no efectivo vive en la capa de aplicación (es un
    ValidationError, no un valor que este cálculo puro pueda devolver)."""
    if es_efectivo:
        monto = min(monto_recibido, saldo_pendiente)
        vuelto = monto_recibido - monto
        return monto, vuelto
    return monto_recibido, Decimal("0")
