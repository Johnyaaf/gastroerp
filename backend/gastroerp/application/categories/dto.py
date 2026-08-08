import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class CreateCategoryInput:
    nombre: str
    parent_id: uuid.UUID | None = None
    orden: int = 0


@dataclass(frozen=True)
class UpdateCategoryInput:
    nombre: str | None = None
    parent_id: uuid.UUID | None = None
    parent_id_provided: bool = False
    orden: int | None = None
