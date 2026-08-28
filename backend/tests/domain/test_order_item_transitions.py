"""
Matriz completa de transiciones de order_items y orders (06_MODULE_02_SPEC.md
§E, §J, §O): adyacencia de estados de cocina/entrega, permiso requerido para
cancelar un ítem desde cada estado, y cancelabilidad de la orden completa.
"""

import pytest

from gastroerp.domain.orders.transitions import (
    ORDER_ITEM_STATES,
    ORDER_SERVICE_STATES,
    is_adjacent_transition,
    is_cancellable_in_progress,
    is_cancellable_in_simple_flow,
    is_order_cancellable,
    prerequisite_state,
    required_cancellation_permission,
)

# --------------------------------------------------------------------------
# Adyacencia de transiciones de cocina/entrega
# --------------------------------------------------------------------------

_VALID_ADJACENT_PAIRS = (
    ("nuevo", "recibido"),
    ("recibido", "en_preparacion"),
    ("en_preparacion", "listo"),
    ("listo", "entregado"),
)


@pytest.mark.parametrize("from_estado,to_estado", _VALID_ADJACENT_PAIRS)
def test_transiciones_adyacentes_validas(from_estado: str, to_estado: str) -> None:
    assert is_adjacent_transition(from_estado, to_estado) is True


@pytest.mark.parametrize(
    "from_estado,to_estado",
    [
        # Saltos de más de un paso.
        ("nuevo", "en_preparacion"),
        ("nuevo", "listo"),
        ("nuevo", "entregado"),
        ("recibido", "listo"),
        ("recibido", "entregado"),
        ("en_preparacion", "entregado"),
        # Retrocesos.
        ("recibido", "nuevo"),
        ("en_preparacion", "recibido"),
        ("listo", "en_preparacion"),
        ("entregado", "listo"),
        # Desde/hacia estados terminales o inexistentes.
        ("entregado", "cancelado"),
        ("cancelado", "nuevo"),
        ("nuevo", "cancelado"),
    ],
)
def test_transiciones_no_adyacentes_son_invalidas(from_estado: str, to_estado: str) -> None:
    assert is_adjacent_transition(from_estado, to_estado) is False


@pytest.mark.parametrize(
    "target_estado,expected_prerequisite",
    [
        ("recibido", "nuevo"),
        ("en_preparacion", "recibido"),
        ("listo", "en_preparacion"),
        ("entregado", "listo"),
    ],
)
def test_prerequisite_state(target_estado: str, expected_prerequisite: str) -> None:
    assert prerequisite_state(target_estado) == expected_prerequisite


@pytest.mark.parametrize("target_estado", ["nuevo", "cancelado", "inexistente"])
def test_prerequisite_state_sin_prerrequisito(target_estado: str) -> None:
    assert prerequisite_state(target_estado) is None


# --------------------------------------------------------------------------
# Permiso requerido para cancelar, por estado (§O)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "estado,expected_permission",
    [
        ("nuevo", "order_items.manage"),
        ("recibido", "order_items.cancel_in_progress"),
        ("en_preparacion", "order_items.cancel_in_progress"),
        ("listo", "order_items.cancel_in_progress"),
        ("entregado", None),
        ("cancelado", None),
    ],
)
def test_required_cancellation_permission_matriz_completa(
    estado: str, expected_permission: str | None
) -> None:
    assert required_cancellation_permission(estado) == expected_permission


def test_matriz_de_permiso_cubre_todos_los_estados_del_dominio() -> None:
    evaluated = {estado: required_cancellation_permission(estado) for estado in ORDER_ITEM_STATES}
    assert evaluated == {
        "nuevo": "order_items.manage",
        "recibido": "order_items.cancel_in_progress",
        "en_preparacion": "order_items.cancel_in_progress",
        "listo": "order_items.cancel_in_progress",
        "entregado": None,
        "cancelado": None,
    }


@pytest.mark.parametrize(
    "estado,esperado",
    [
        ("nuevo", True),
        ("recibido", False),
        ("en_preparacion", False),
        ("listo", False),
        ("entregado", False),
        ("cancelado", False),
    ],
)
def test_is_cancellable_in_simple_flow(estado: str, esperado: bool) -> None:
    assert is_cancellable_in_simple_flow(estado) is esperado


@pytest.mark.parametrize(
    "estado,esperado",
    [
        ("nuevo", False),
        ("recibido", True),
        ("en_preparacion", True),
        ("listo", True),
        ("entregado", False),
        ("cancelado", False),
    ],
)
def test_is_cancellable_in_progress(estado: str, esperado: bool) -> None:
    assert is_cancellable_in_progress(estado) is esperado


# --------------------------------------------------------------------------
# Cancelabilidad de la orden completa (orders.cancel, Incremento 3)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "estado_servicio,esperado",
    [
        ("abierta", True),
        ("en_preparacion", True),
        ("servida", True),
        ("anulada", False),
        ("cerrada", False),
    ],
)
def test_is_order_cancellable(estado_servicio: str, esperado: bool) -> None:
    assert is_order_cancellable(estado_servicio) is esperado


def test_is_order_cancellable_cubre_todos_los_estados_del_dominio() -> None:
    evaluated = {estado: is_order_cancellable(estado) for estado in ORDER_SERVICE_STATES}
    assert evaluated == {
        "abierta": True,
        "en_preparacion": True,
        "servida": True,
        "anulada": False,
        "cerrada": False,
    }
