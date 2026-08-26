import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class OpenCashSessionInput:
    cash_register_id: uuid.UUID
    fondo_inicial: Decimal


@dataclass(frozen=True)
class CloseCashSessionInput:
    efectivo_contado: Decimal


@dataclass(frozen=True)
class CreateCashMovementInput:
    tipo: str
    monto: Decimal
    motivo: str


@dataclass(frozen=True)
class CreateCashRegisterInput:
    location_id: uuid.UUID
    nombre: str


@dataclass(frozen=True)
class UpdateCashRegisterInput:
    nombre: str | None = None
