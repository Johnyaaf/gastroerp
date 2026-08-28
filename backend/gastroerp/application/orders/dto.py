import uuid
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class CreateOrderItemInput:
    client_request_id: uuid.UUID
    product_id: uuid.UUID
    cantidad: Decimal
    product_variant_id: uuid.UUID | None = None
    comentario: str | None = None
    modifier_ids: tuple[uuid.UUID, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class CreateOrderInput:
    client_request_id: uuid.UUID
    location_id: uuid.UUID
    tipo: str
    table_id: uuid.UUID | None = None
    items: tuple[CreateOrderItemInput, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class CancelOrderItemInput:
    cancellation_reason_id: uuid.UUID
    cancelacion_detalle: str | None = None
    # Obligatorio solo si el ítem ya consumió inventario (item.recipe_id
    # IS NOT NULL, es decir ya pasó por send_to_kitchen) — 10_MODULE_04_SPEC.md
    # v1.3 §E.3: "merma" (no vuelve al stock) o "devolucion_venta" (sí
    # vuelve, AJUSTE_POSITIVO). Ignorado si el ítem nunca consumió nada.
    inventory_disposition: str | None = None


@dataclass(frozen=True)
class CancelOrderInput:
    cancellation_reason_id: uuid.UUID
    cancelacion_detalle: str | None = None
