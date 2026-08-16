"""
Reglas puras de transición de estado de `order_items` y `orders`
(06_MODULE_02_SPEC.md §E) — sin dependencias de FastAPI ni de la base de
datos, para poder testear la matriz completa en aislamiento
(02_ARCHITECTURE.md §1.2, 06_MODULE_02_SPEC.md §L "Dominio").

Este incremento (Módulo 02, Incremento 1) solo implementa la cancelación de
`order_items` en el tramo `nuevo`/`recibido` (decisión §O, permiso
`order_items.manage`). Las transiciones de cocina (`recibido→en_preparacion
→listo`), entrega (`listo→entregado`) y la cancelación escalonada desde
`en_preparacion`/`listo` (`order_items.cancel_in_progress`) son del
Incremento 2 — no se modela su matriz aquí todavía, para no construir lógica
de un caso de uso que no existe (regla de disciplina de incrementos,
AGENTS.md).
"""

ORDER_ITEM_STATES: tuple[str, ...] = (
    "nuevo",
    "recibido",
    "en_preparacion",
    "listo",
    "entregado",
    "cancelado",
)

# Tramo cancelable en este incremento: nuevo/recibido, vía order_items.manage.
# entregado nunca es cancelable en este módulo, bajo ninguna condición ni
# permiso (decisión §O, sin excepción). en_preparacion/listo requieren el
# permiso order_items.cancel_in_progress del Incremento 2 — en este
# incremento se rechazan igual que entregado (no hay vía todavía).
_CANCELLABLE_STATES_INCREMENTO_1: frozenset[str] = frozenset({"nuevo", "recibido"})


def is_cancellable_in_simple_flow(estado: str) -> bool:
    """
    True si `estado` puede cancelarse con el flujo simplificado de este
    incremento (motivo + `order_items.manage`, sin escalamiento de permiso).
    """
    return estado in _CANCELLABLE_STATES_INCREMENTO_1
