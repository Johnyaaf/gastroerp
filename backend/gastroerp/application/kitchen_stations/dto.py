import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class CreateKitchenStationInput:
    location_id: uuid.UUID
    nombre: str


@dataclass(frozen=True)
class UpdateKitchenStationInput:
    nombre: str | None = None
    activo: bool | None = None
