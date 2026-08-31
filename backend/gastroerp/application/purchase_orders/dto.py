import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class PurchaseItemInput:
    ingredient_id: uuid.UUID
    cantidad_pedida: Decimal
    costo_unitario_estimado: Decimal


@dataclass(frozen=True)
class CreatePurchaseOrderInput:
    location_id: uuid.UUID
    supplier_id: uuid.UUID
    fecha: date
    items: list[PurchaseItemInput] = field(default_factory=list)


@dataclass(frozen=True)
class UpdatePurchaseOrderInput:
    supplier_id: uuid.UUID | None = None
    fecha: date | None = None
    # `None` = no tocar los ítems actuales. Una lista (incluso vacía) =
    # reemplazo completo del set de `purchase_items` — única forma de
    # agregar/editar/quitar ítems (12_MODULE_05_SPEC.md v1.0 §H: no existe
    # un sub-endpoint por ítem, solo este PATCH del header completo).
    items: list[PurchaseItemInput] | None = None
