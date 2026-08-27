import uuid
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class RecipeItemInput:
    ingredient_id: uuid.UUID
    cantidad: Decimal
    unit_of_measure_id: uuid.UUID
    merma_pct: Decimal = Decimal("0")
    es_opcional: bool = False
    es_descontable: bool = True


@dataclass(frozen=True)
class CreateRecipeInput:
    product_id: uuid.UUID
    rendimiento_porciones: int
    items: list[RecipeItemInput] = field(default_factory=list)


@dataclass(frozen=True)
class UpdateRecipeInput:
    """"Editar" una receta vigente: nunca muta la versión, siempre cierra la
    vigente y crea una versión nueva con estos datos (§E)."""

    rendimiento_porciones: int
    items: list[RecipeItemInput] = field(default_factory=list)
