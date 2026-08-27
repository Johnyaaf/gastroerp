import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CreateIngredientInput:
    location_id: uuid.UUID
    nombre: str
    unit_of_measure_id: uuid.UUID
    stock_minimo: Decimal = Decimal("0")


@dataclass(frozen=True)
class UpdateIngredientInput:
    nombre: str | None = None
    unit_of_measure_id: uuid.UUID | None = None
    stock_minimo: Decimal | None = None
