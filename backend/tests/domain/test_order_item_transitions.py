"""Matriz de validez de cancelación de order_items en el tramo simplificado
del Incremento 1 (06_MODULE_02_SPEC.md §E, §O)."""

import pytest

from gastroerp.domain.orders.transitions import ORDER_ITEM_STATES, is_cancellable_in_simple_flow


@pytest.mark.parametrize(
    "estado,esperado",
    [
        ("nuevo", True),
        ("recibido", True),
        ("en_preparacion", False),
        ("listo", False),
        ("entregado", False),
        ("cancelado", False),
    ],
)
def test_is_cancellable_in_simple_flow(estado: str, esperado: bool) -> None:
    assert is_cancellable_in_simple_flow(estado) is esperado


def test_matriz_cubre_todos_los_estados_del_dominio() -> None:
    evaluated = {estado: is_cancellable_in_simple_flow(estado) for estado in ORDER_ITEM_STATES}
    assert evaluated == {
        "nuevo": True,
        "recibido": True,
        "en_preparacion": False,
        "listo": False,
        "entregado": False,
        "cancelado": False,
    }
