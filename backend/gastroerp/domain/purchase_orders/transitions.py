"""
Reglas puras de transición de estado de `purchase_orders`
(12_MODULE_05_SPEC.md v1.0 §E) — sin dependencias de FastAPI ni de la base
de datos, mismo criterio ya usado en `domain/orders/transitions.py` (única
fuente de verdad de la matriz, usada tanto por los tests de este módulo
como por `application/purchase_orders/use_cases.py`, para que ambos no
puedan divergir).

`PURCHASE_ORDER_STATES` reserva los 5 valores completos del dominio (§D):

    borrador → enviada → recibida_parcial → recibida_completa
       ↓            ↓
    cancelada   cancelada

Incremento 1 (§K, este incremento): solo `borrador`/`enviada`/`cancelada`
son alcanzables — ningún caso de uso de este incremento asigna
`recibida_parcial`/`recibida_completa` (eso ocurre automáticamente al
registrar una `purchases`, Incremento 2, que todavía no existe). Por eso
`is_purchase_order_cancellable`/`is_purchase_order_editable` deben
rechazar esos 2 estados igual que cualquier otro no contemplado — la
matriz completa se testea explícitamente en `tests/domain/
test_purchase_order_transitions.py`, incluidos los 2 estados todavía
inalcanzables, para no depender de que nadie los ejercite en la práctica.
"""

PURCHASE_ORDER_STATES: tuple[str, ...] = (
    "borrador",
    "enviada",
    "recibida_parcial",
    "recibida_completa",
    "cancelada",
)

# Editable = se pueden agregar/editar/quitar purchase_items (§E: "borrador:
# editable ... enviada: ya no se editan los ítems").
_EDITABLE_STATES: frozenset[str] = frozenset({"borrador"})

# Enviable = borrador -> enviada (§E, única transición de avance manual de
# este incremento; recibida_parcial/recibida_completa son automáticas,
# disparadas por `purchases`, Incremento 2).
_SENDABLE_STATES: frozenset[str] = frozenset({"borrador"})

# Cancelable = solo borrador o enviada (§E: "no desde recibida_parcial/
# recibida_completa -- ya hay stock real de por medio, cancelar ahí no
# tiene sentido de negocio; una recepción incorrecta se corrige con
# devolución, D1, no cancelando la orden").
CANCELLABLE_PURCHASE_ORDER_STATES: frozenset[str] = frozenset({"borrador", "enviada"})


def is_purchase_order_editable(estado: str) -> bool:
    """True si los `purchase_items` de una orden en `estado` todavía se
    pueden agregar/editar/quitar."""
    return estado in _EDITABLE_STATES


def is_purchase_order_sendable(estado: str) -> bool:
    """True si una orden en `estado` puede transicionar a `enviada`."""
    return estado in _SENDABLE_STATES


def is_purchase_order_cancellable(estado: str) -> bool:
    """True si una orden en `estado` puede cancelarse — nunca desde
    `recibida_parcial`/`recibida_completa`, aunque en este incremento
    ningún camino real las produzca todavía (ver docstring del módulo)."""
    return estado in CANCELLABLE_PURCHASE_ORDER_STATES
