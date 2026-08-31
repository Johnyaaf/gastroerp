from dataclasses import dataclass


@dataclass(frozen=True)
class CreateSupplierInput:
    nombre: str
    rut: str
    condiciones_pago: str | None = None


@dataclass(frozen=True)
class UpdateSupplierInput:
    nombre: str | None = None
    rut: str | None = None
    condiciones_pago: str | None = None
