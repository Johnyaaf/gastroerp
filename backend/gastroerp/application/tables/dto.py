import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CreateTableInput:
    location_id: uuid.UUID
    numero: int
    capacidad: int
    nombre: str | None = None
    zona: str | None = None
    posicion_x: Decimal | None = None
    posicion_y: Decimal | None = None


@dataclass(frozen=True)
class UpdateTableInput:
    numero: int | None = None
    capacidad: int | None = None
    nombre: str | None = None
    zona: str | None = None
    posicion_x: Decimal | None = None
    posicion_y: Decimal | None = None
