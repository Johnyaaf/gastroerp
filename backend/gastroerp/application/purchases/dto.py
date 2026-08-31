import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class PurchaseReceiptItemInput:
    ingredient_id: uuid.UUID
    cantidad_recibida: Decimal
    costo_unitario_real: Decimal


@dataclass(frozen=True)
class CreatePurchaseInput:
    location_id: uuid.UUID
    supplier_id: uuid.UUID
    fecha: date
    purchase_order_id: uuid.UUID | None = None
    numero_documento: str | None = None
    items: list[PurchaseReceiptItemInput] = field(default_factory=list)
