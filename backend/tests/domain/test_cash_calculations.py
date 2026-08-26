"""Tests de dominio de Caja (08_MODULE_03_CAJA_SPEC.md §F.4, §F.7, §L
"Dominio"): cálculo de arqueo, cuadre y vuelto, puros, sin base de datos."""

from decimal import Decimal

from gastroerp.domain.cash.calculations import (
    calculate_diferencia,
    calculate_efectivo_esperado,
    calculate_payment_amounts,
    calculate_saldo_pendiente,
)


def test_efectivo_esperado_solo_fondo_inicial_sin_movimientos_ni_pagos() -> None:
    result = calculate_efectivo_esperado(
        fondo_inicial=Decimal("50000"),
        pagos_efectivo=Decimal("0"),
        ingresos=Decimal("0"),
        egresos_y_retiros=Decimal("0"),
    )
    assert result == Decimal("50000")


def test_efectivo_esperado_suma_ingresos_y_resta_egresos_y_retiros() -> None:
    result = calculate_efectivo_esperado(
        fondo_inicial=Decimal("50000"),
        pagos_efectivo=Decimal("0"),
        ingresos=Decimal("10000"),
        egresos_y_retiros=Decimal("15000"),
    )
    assert result == Decimal("45000")


def test_efectivo_esperado_incluye_pagos_en_efectivo_del_turno() -> None:
    """§D/§F.7 (Incremento 2): fondo inicial + pagos en efectivo del turno
    + ingresos manuales - egresos/retiros."""
    result = calculate_efectivo_esperado(
        fondo_inicial=Decimal("50000"),
        pagos_efectivo=Decimal("120000"),
        ingresos=Decimal("10000"),
        egresos_y_retiros=Decimal("15000"),
    )
    assert result == Decimal("165000")


def test_diferencia_positiva_cuando_sobra_efectivo() -> None:
    result = calculate_diferencia(efectivo_contado=Decimal("52000"), efectivo_esperado=Decimal("50000"))
    assert result == Decimal("2000")


def test_diferencia_negativa_cuando_falta_efectivo() -> None:
    result = calculate_diferencia(efectivo_contado=Decimal("48000"), efectivo_esperado=Decimal("50000"))
    assert result == Decimal("-2000")


def test_diferencia_cero_cuando_cuadra_exacto() -> None:
    result = calculate_diferencia(efectivo_contado=Decimal("50000"), efectivo_esperado=Decimal("50000"))
    assert result == Decimal("0")


def test_saldo_pendiente_positivo_cuando_falta_cobrar() -> None:
    result = calculate_saldo_pendiente(total=Decimal("10000"), total_pagado=Decimal("6000"))
    assert result == Decimal("4000")


def test_saldo_pendiente_cero_cuando_cuadra_exacto() -> None:
    result = calculate_saldo_pendiente(total=Decimal("10000"), total_pagado=Decimal("10000"))
    assert result == Decimal("0")


def test_saldo_pendiente_negativo_cuando_hay_excedente() -> None:
    result = calculate_saldo_pendiente(total=Decimal("10000"), total_pagado=Decimal("12000"))
    assert result == Decimal("-2000")


def test_pago_efectivo_exacto_sin_vuelto() -> None:
    monto, vuelto = calculate_payment_amounts(
        es_efectivo=True, monto_recibido=Decimal("10000"), saldo_pendiente=Decimal("10000")
    )
    assert monto == Decimal("10000")
    assert vuelto == Decimal("0")


def test_pago_efectivo_con_vuelto_capa_monto_al_saldo_pendiente() -> None:
    """Criterio de aceptación explícito de §K: monto_recibido $15.000 sobre
    saldo pendiente $10.000 en efectivo -> monto=$10.000 (capado), vuelto=$5.000."""
    monto, vuelto = calculate_payment_amounts(
        es_efectivo=True, monto_recibido=Decimal("15000"), saldo_pendiente=Decimal("10000")
    )
    assert monto == Decimal("10000")
    assert vuelto == Decimal("5000")


def test_pago_no_efectivo_nunca_tiene_vuelto() -> None:
    monto, vuelto = calculate_payment_amounts(
        es_efectivo=False, monto_recibido=Decimal("10000"), saldo_pendiente=Decimal("10000")
    )
    assert monto == Decimal("10000")
    assert vuelto == Decimal("0")


def test_pago_no_efectivo_por_debajo_del_saldo_no_se_capa() -> None:
    """Un pago parcial no efectivo se aplica tal cual, sin capar (capar
    solo tiene sentido junto con el concepto de vuelto, exclusivo de
    efectivo)."""
    monto, vuelto = calculate_payment_amounts(
        es_efectivo=False, monto_recibido=Decimal("4000"), saldo_pendiente=Decimal("10000")
    )
    assert monto == Decimal("4000")
    assert vuelto == Decimal("0")
