"""
Tests de dominio de recepción de compras (12_MODULE_05_SPEC.md v1.1 §E,
§F.1): cálculo puro del costo promedio ponderado y de la transición
automática de estado de la orden por recepción, sin base de datos.
"""

from decimal import Decimal

from gastroerp.domain.purchases.calculations import (
    calculate_purchase_order_receipt_state,
    calculate_weighted_average_cost,
)

# --------------------------------------------------------------------------
# CPP (§F.1)
# --------------------------------------------------------------------------


def test_stock_previo_en_cero_el_cpp_arranca_en_el_costo_de_la_recepcion() -> None:
    """Caso más común (§A): `ingredient_stocks` nunca fue alimentado por
    ningún flujo real hasta este incremento — toda fila nueva arranca en 0."""
    result = calculate_weighted_average_cost(
        stock_anterior=Decimal("0"),
        cpp_anterior=Decimal("0"),
        cantidad_recibida=Decimal("10"),
        costo_unitario_real=Decimal("500"),
    )
    assert result == Decimal("500")


def test_stock_previo_positivo_mismo_costo_no_cambia_el_cpp() -> None:
    result = calculate_weighted_average_cost(
        stock_anterior=Decimal("20"),
        cpp_anterior=Decimal("500"),
        cantidad_recibida=Decimal("10"),
        costo_unitario_real=Decimal("500"),
    )
    assert result == Decimal("500")


def test_stock_previo_positivo_costo_distinto_calcula_promedio_ponderado() -> None:
    # (20 * 500 + 10 * 800) / 30 = (10000 + 8000) / 30 = 600
    result = calculate_weighted_average_cost(
        stock_anterior=Decimal("20"),
        cpp_anterior=Decimal("500"),
        cantidad_recibida=Decimal("10"),
        costo_unitario_real=Decimal("800"),
    )
    assert result == Decimal("600")


def test_formula_exacta_de_f1_con_decimales() -> None:
    # (12.5 * 340.50 + 7.25 * 400.00) / 19.75
    stock_anterior = Decimal("12.5")
    cpp_anterior = Decimal("340.50")
    cantidad_recibida = Decimal("7.25")
    costo_unitario_real = Decimal("400.00")
    esperado = (stock_anterior * cpp_anterior + cantidad_recibida * costo_unitario_real) / (
        stock_anterior + cantidad_recibida
    )
    result = calculate_weighted_average_cost(
        stock_anterior=stock_anterior,
        cpp_anterior=cpp_anterior,
        cantidad_recibida=cantidad_recibida,
        costo_unitario_real=costo_unitario_real,
    )
    assert result == esperado


def test_stock_previo_negativo_aplica_la_formula_literal() -> None:
    """Módulo 04 permite stock negativo (consumo sin bloqueo, §O punto 2 de
    ese módulo) — la fórmula de §F.1 se aplica tal cual, sin una regla
    especial no pedida para este caso."""
    # (-5 * 300 + 20 * 450) / 15 = (-1500 + 9000) / 15 = 500
    result = calculate_weighted_average_cost(
        stock_anterior=Decimal("-5"),
        cpp_anterior=Decimal("300"),
        cantidad_recibida=Decimal("20"),
        costo_unitario_real=Decimal("450"),
    )
    assert result == Decimal("500")


def test_stock_previo_negativo_que_cancela_exacto_con_lo_recibido_no_divide_por_cero() -> None:
    """Caso límite no cubierto por §F.1: `stock_anterior + cantidad_recibida
    == 0` (ej. -10 + 10) sería un `ZeroDivisionError` real con la fórmula
    literal — se degrada al mismo resultado que el caso stock_anterior=0."""
    result = calculate_weighted_average_cost(
        stock_anterior=Decimal("-10"),
        cpp_anterior=Decimal("300"),
        cantidad_recibida=Decimal("10"),
        costo_unitario_real=Decimal("450"),
    )
    assert result == Decimal("450")


# --------------------------------------------------------------------------
# Transición automática de estado de la orden por recepción (§E)
# --------------------------------------------------------------------------


def test_todos_los_items_cubiertos_es_recibida_completa() -> None:
    coverage = [(Decimal("10"), Decimal("10")), (Decimal("5"), Decimal("5"))]
    assert calculate_purchase_order_receipt_state(coverage) == "recibida_completa"


def test_un_item_incompleto_es_recibida_parcial() -> None:
    coverage = [(Decimal("10"), Decimal("10")), (Decimal("5"), Decimal("2"))]
    assert calculate_purchase_order_receipt_state(coverage) == "recibida_parcial"


def test_ningun_item_recibido_todavia_es_recibida_parcial() -> None:
    coverage = [(Decimal("10"), Decimal("0")), (Decimal("5"), Decimal("0"))]
    assert calculate_purchase_order_receipt_state(coverage) == "recibida_parcial"


def test_sobre_recepcion_de_todos_los_items_sigue_siendo_completa() -> None:
    """Recibir más de lo pedido no está bloqueado (§J no lo lista) — si
    todos los ítems quedan cubiertos (incluso de sobra), la orden queda
    completa igual."""
    coverage = [(Decimal("10"), Decimal("15")), (Decimal("5"), Decimal("5"))]
    assert calculate_purchase_order_receipt_state(coverage) == "recibida_completa"


def test_un_solo_item_de_un_solo_ingrediente_cubierto_exacto() -> None:
    coverage = [(Decimal("10"), Decimal("10"))]
    assert calculate_purchase_order_receipt_state(coverage) == "recibida_completa"
