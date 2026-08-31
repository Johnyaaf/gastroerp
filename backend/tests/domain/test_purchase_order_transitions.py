"""
Matriz completa de transiciones de `purchase_orders`
(12_MODULE_05_SPEC.md v1.0 §E, Incremento 1) — incluye explícitamente los
2 estados todavía inalcanzables en este incremento (`recibida_parcial`/
`recibida_completa`, reservados para cuando exista `purchases`,
Incremento 2) para confirmar que ninguno de los dos habilita edición,
envío ni cancelación por accidente.
"""

import pytest

from gastroerp.domain.purchase_orders.transitions import (
    CANCELLABLE_PURCHASE_ORDER_STATES,
    PURCHASE_ORDER_STATES,
    is_purchase_order_cancellable,
    is_purchase_order_editable,
    is_purchase_order_sendable,
)


def test_purchase_order_states_tiene_los_5_valores_reservados() -> None:
    assert PURCHASE_ORDER_STATES == (
        "borrador",
        "enviada",
        "recibida_parcial",
        "recibida_completa",
        "cancelada",
    )


@pytest.mark.parametrize(
    "estado,esperado",
    [
        ("borrador", True),
        ("enviada", False),
        ("recibida_parcial", False),
        ("recibida_completa", False),
        ("cancelada", False),
    ],
)
def test_is_purchase_order_editable(estado: str, esperado: bool) -> None:
    assert is_purchase_order_editable(estado) is esperado


def test_is_purchase_order_editable_cubre_todos_los_estados_del_dominio() -> None:
    evaluated = {estado: is_purchase_order_editable(estado) for estado in PURCHASE_ORDER_STATES}
    assert evaluated == {
        "borrador": True,
        "enviada": False,
        "recibida_parcial": False,
        "recibida_completa": False,
        "cancelada": False,
    }


@pytest.mark.parametrize(
    "estado,esperado",
    [
        ("borrador", True),
        ("enviada", False),
        ("recibida_parcial", False),
        ("recibida_completa", False),
        ("cancelada", False),
    ],
)
def test_is_purchase_order_sendable(estado: str, esperado: bool) -> None:
    assert is_purchase_order_sendable(estado) is esperado


@pytest.mark.parametrize(
    "estado,esperado",
    [
        ("borrador", True),
        ("enviada", True),
        # Ambos todavía inalcanzables en este incremento (§K, Incremento 1
        # no asigna ninguno) — igual deben quedar rechazados, no
        # "silenciosamente permitidos" solo porque ningún código real los
        # produce todavía.
        ("recibida_parcial", False),
        ("recibida_completa", False),
        ("cancelada", False),
    ],
)
def test_is_purchase_order_cancellable(estado: str, esperado: bool) -> None:
    assert is_purchase_order_cancellable(estado) is esperado


def test_is_purchase_order_cancellable_cubre_todos_los_estados_del_dominio() -> None:
    evaluated = {estado: is_purchase_order_cancellable(estado) for estado in PURCHASE_ORDER_STATES}
    assert evaluated == {
        "borrador": True,
        "enviada": True,
        "recibida_parcial": False,
        "recibida_completa": False,
        "cancelada": False,
    }


def test_cancellable_states_constant_coincide_con_la_funcion() -> None:
    """Mismo set usado por `application/purchase_orders/use_cases.py` en el
    `UPDATE ... WHERE estado IN (...)` condicional — no debe divergir de
    `is_purchase_order_cancellable`."""
    assert CANCELLABLE_PURCHASE_ORDER_STATES == {"borrador", "enviada"}
