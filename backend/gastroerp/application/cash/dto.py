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


@dataclass(frozen=True)
class RegisterPaymentInput:
    cash_session_id: uuid.UUID
    payment_method_id: uuid.UUID
    monto_recibido: Decimal
    pos_terminal_id: uuid.UUID | None = None
    numero_operacion: str | None = None
    codigo_autorizacion: str | None = None
    referencia_transferencia: str | None = None
    # Independiente de monto_recibido/monto/vuelto (08_MODULE_03_CAJA_SPEC.md
    # §F.4b) — nunca participa del cuadre de la orden ni del arqueo de caja.
    propina: Decimal = Decimal("0")


@dataclass(frozen=True)
class VoidPaymentInput:
    cancellation_reason_id: uuid.UUID
    cancelacion_detalle: str | None = None
