import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class CreatePaymentMethodInput:
    nombre: str
    tipo: str


@dataclass(frozen=True)
class UpdatePaymentMethodInput:
    nombre: str | None = None
    tipo: str | None = None


@dataclass(frozen=True)
class CreatePosTerminalInput:
    location_id: uuid.UUID
    nombre: str
    proveedor: str | None = None
    codigo_comercio: str | None = None


@dataclass(frozen=True)
class UpdatePosTerminalInput:
    nombre: str | None = None
    proveedor: str | None = None
    codigo_comercio: str | None = None
