"""
Reglas puras de transición de estado de `order_items` y `orders`
(06_MODULE_02_SPEC.md §E) — sin dependencias de FastAPI ni de la base de
datos, para poder testear la matriz completa en aislamiento
(02_ARCHITECTURE.md §1.2, 06_MODULE_02_SPEC.md §L "Dominio").

Incremento 2: se agregan las transiciones de cocina/entrega
(`nuevo→recibido→en_preparacion→listo→entregado`) y la cancelación
escalonada por permiso (§O) — `required_cancellation_permission` es la
ÚNICA fuente de verdad de qué permiso exige cancelar desde cada estado,
usada tanto por los tests de este módulo como por
`application/orders/use_cases.py::cancel_item`, para que ambos no puedan
divergir.

Incremento 3 (Módulo 02): se agrega la cancelabilidad de
`orders.estado_servicio` (anulación de orden completa, `orders.cancel`) —
cualquier estado no terminal (abierta/en_preparacion/servida).

Incremento 3 (Módulo 04, 10_MODULE_04_SPEC.md v1.3 §E.3/§O punto 1):
`order_items.cancel_in_progress` se amplía para cubrir `recibido` en
adelante — antes solo `en_preparacion`/`listo`. El límite de permiso pasa a
coincidir exactamente con el límite de consumo real de inventario
(`application/orders/use_cases.py::send_to_kitchen`, que consume en la
transición `nuevo -> recibido`): `nuevo` (sin consumo todavía,
`order_items.manage` alcanza), `recibido` en adelante (consumo real ya
ocurrido, requiere `cancel_in_progress`, GERENTE/ADMIN).
"""

ORDER_ITEM_STATES: tuple[str, ...] = (
    "nuevo",
    "recibido",
    "en_preparacion",
    "listo",
    "entregado",
    "cancelado",
)

# Transición adyacente válida desde cada estado "hacia adelante" — cualquier
# salto (ej. nuevo -> listo directo) es inválido (06_MODULE_02_SPEC.md §J).
_NEXT_STATE: dict[str, str] = {
    "nuevo": "recibido",
    "recibido": "en_preparacion",
    "en_preparacion": "listo",
    "listo": "entregado",
}

# Inverso de _NEXT_STATE: dado un estado destino, cuál es el único estado de
# origen válido. Usado por send_to_kitchen/update_kitchen_status/deliver
# para construir el `UPDATE ... WHERE estado = :origen_esperado` condicional.
_PREREQUISITE_STATE: dict[str, str] = {to: frm for frm, to in _NEXT_STATE.items()}


def is_adjacent_transition(from_estado: str, to_estado: str) -> bool:
    """True si `to_estado` es el único paso siguiente válido desde `from_estado`."""
    return _NEXT_STATE.get(from_estado) == to_estado


def prerequisite_state(target_estado: str) -> str | None:
    """Estado de origen exigido para alcanzar `target_estado`, o None si
    `target_estado` no es alcanzable por una transición de avance normal
    (ej. "nuevo", o un estado que no existe)."""
    return _PREREQUISITE_STATE.get(target_estado)


# Cancelación escalonada por estado y permiso (decisión cerrada §O, límite
# ampliado en el Incremento 3 de Módulo 04 — ver docstring del módulo):
# - nuevo (sin consumo de inventario todavía): order_items.manage.
# - recibido/en_preparacion/listo (consumo real ya ocurrido en la
#   transición nuevo -> recibido): exclusivamente
#   order_items.cancel_in_progress (GERENTE/ADMIN), motivo obligatorio sin
#   excepción, siempre auditado.
# - entregado/cancelado: ninguna vía, sin importar el permiso que tenga el
#   actor — no es una cuestión de permiso, es una transición inexistente.
_CANCELLATION_PERMISSION_BY_STATE: dict[str, str] = {
    "nuevo": "order_items.manage",
    "recibido": "order_items.cancel_in_progress",
    "en_preparacion": "order_items.cancel_in_progress",
    "listo": "order_items.cancel_in_progress",
}


def required_cancellation_permission(estado: str) -> str | None:
    """
    Permiso exigido para cancelar un order_item actualmente en `estado`, o
    `None` si no existe ninguna vía de cancelación desde ese estado en este
    módulo (entregado, cancelado, o cualquier valor no reconocido).
    """
    return _CANCELLATION_PERMISSION_BY_STATE.get(estado)


def is_cancellable_in_simple_flow(estado: str) -> bool:
    """
    True si `estado` puede cancelarse con el flujo simplificado (tramo
    `nuevo`, `order_items.manage`, sin escalamiento de permiso).
    Conservada por compatibilidad y como forma legible de consultar el
    tramo simple sin importar el código de permiso literal.
    """
    return required_cancellation_permission(estado) == "order_items.manage"


def is_cancellable_in_progress(estado: str) -> bool:
    """True si `estado` solo es cancelable con `order_items.cancel_in_progress`
    (tramo recibido/en_preparacion/listo, exclusivo GERENTE/ADMIN — desde
    `recibido` ya hubo consumo real de inventario)."""
    return required_cancellation_permission(estado) == "order_items.cancel_in_progress"


ORDER_SERVICE_STATES: tuple[str, ...] = ("abierta", "en_preparacion", "servida", "anulada", "cerrada")

# orders.cancel anula desde cualquier estado no terminal (§F.5, §G). anulada
# y cerrada son terminales — cerrada nunca se produce en este módulo, pero
# se excluye igual por completitud del enum.
_CANCELLABLE_ORDER_SERVICE_STATES: frozenset[str] = frozenset({"abierta", "en_preparacion", "servida"})


def is_order_cancellable(estado_servicio: str) -> bool:
    """True si una orden en `estado_servicio` puede anularse por completo
    (`orders.cancel`) — cualquier estado no terminal."""
    return estado_servicio in _CANCELLABLE_ORDER_SERVICE_STATES
