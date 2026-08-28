import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class CreateIngredientInput:
    nombre: str
    unit_of_measure_id: uuid.UUID


@dataclass(frozen=True)
class UpdateIngredientInput:
    nombre: str | None = None
    unit_of_measure_id: uuid.UUID | None = None
