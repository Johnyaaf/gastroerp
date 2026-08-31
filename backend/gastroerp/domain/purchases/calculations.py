"""
Cálculos puros de recepción de compras (12_MODULE_05_SPEC.md v1.1 §E, §F.1)
— sin dependencias de base de datos, mismo criterio ya usado en
`domain/cash/calculations.py`/`domain/orders/transitions.py`: única fuente
de verdad, testeable en aislamiento, usada tanto por los tests de dominio
como por `application/purchases/use_cases.py`.
"""

from decimal import Decimal


def calculate_weighted_average_cost(
    *,
    stock_anterior: Decimal,
    cpp_anterior: Decimal,
    cantidad_recibida: Decimal,
    costo_unitario_real: Decimal,
) -> Decimal:
    """§F.1, fórmula exacta:

        nuevo_cpp = (stock_anterior × cpp_anterior + cantidad_recibida × costo_unitario_real)
                    / (stock_anterior + cantidad_recibida)

    `stock_anterior = 0` (caso más común: `ingredient_stocks` nunca fue
    alimentado por ningún flujo real hasta este incremento, §A) reduce la
    fórmula a `costo_unitario_real` — el CPP arranca exactamente en el
    costo de esta primera recepción.

    Caso límite no cubierto explícitamente por §F.1: Módulo 04 permite
    `stock_actual` negativo (consumo sin bloqueo por stock insuficiente,
    §O punto 2 de ese módulo), así que `stock_anterior + cantidad_recibida`
    puede dar exactamente 0 (ej. -10 + 10) — dividir por cero sería un
    `ZeroDivisionError` real, nunca aceptable. Se degrada al mismo
    resultado que ya produce la fórmula cuando `stock_anterior = 0`: el
    costo de esta recepción sola, la salida menos sorprendente disponible
    sin inventar una regla de negocio nueva.
    """
    denominador = stock_anterior + cantidad_recibida
    if denominador == 0:
        return costo_unitario_real
    return (stock_anterior * cpp_anterior + cantidad_recibida * costo_unitario_real) / denominador


def calculate_purchase_order_receipt_state(coverage: list[tuple[Decimal, Decimal]]) -> str:
    """§E: dispara automáticamente al registrar una `purchases` con
    `purchase_order_id` — compara `SUM(cantidad_recibida)` por ingrediente
    contra `cantidad_pedida`. `coverage` es la lista de
    `(cantidad_pedida, cantidad_recibida_acumulada)` de cada ingrediente
    de la orden (ya agregada por ingrediente, con 0 para los que todavía no
    recibieron nada). Devuelve `"recibida_completa"` si TODOS los ítems
    están cubiertos (`recibida_acumulada >= cantidad_pedida`), o
    `"recibida_parcial"` en cualquier otro caso — solo se llama después de
    registrar al menos una recepción real contra la orden, así que el caso
    "nada recibido todavía" no es alcanzable en la práctica.
    """
    if all(recibida >= pedida for pedida, recibida in coverage):
        return "recibida_completa"
    return "recibida_parcial"
