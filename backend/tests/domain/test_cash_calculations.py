"""Tests de dominio de Caja (08_MODULE_03_CAJA_SPEC.md §F.7, §L "Dominio"):
cálculo de arqueo puro, sin base de datos."""

from decimal import Decimal

from gastroerp.domain.cash.calculations import calculate_diferencia, calculate_efectivo_esperado


def test_efectivo_esperado_solo_fondo_inicial_sin_movimientos() -> None:
    result = calculate_efectivo_esperado(
        fondo_inicial=Decimal("50000"), ingresos=Decimal("0"), egresos_y_retiros=Decimal("0")
    )
    assert result == Decimal("50000")


def test_efectivo_esperado_suma_ingresos_y_resta_egresos_y_retiros() -> None:
    result = calculate_efectivo_esperado(
        fondo_inicial=Decimal("50000"), ingresos=Decimal("10000"), egresos_y_retiros=Decimal("15000")
    )
    assert result == Decimal("45000")


def test_diferencia_positiva_cuando_sobra_efectivo() -> None:
    result = calculate_diferencia(efectivo_contado=Decimal("52000"), efectivo_esperado=Decimal("50000"))
    assert result == Decimal("2000")


def test_diferencia_negativa_cuando_falta_efectivo() -> None:
    result = calculate_diferencia(efectivo_contado=Decimal("48000"), efectivo_esperado=Decimal("50000"))
    assert result == Decimal("-2000")


def test_diferencia_cero_cuando_cuadra_exacto() -> None:
    result = calculate_diferencia(efectivo_contado=Decimal("50000"), efectivo_esperado=Decimal("50000"))
    assert result == Decimal("0")
