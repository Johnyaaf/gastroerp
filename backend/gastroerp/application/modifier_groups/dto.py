import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CreateModifierGroupInput:
    nombre: str
    tipo_seleccion: str
    obligatorio: bool = False
    min_selecciones: int = 0
    max_selecciones: int = 1


@dataclass(frozen=True)
class UpdateModifierGroupInput:
    nombre: str | None = None
    tipo_seleccion: str | None = None
    obligatorio: bool | None = None
    min_selecciones: int | None = None
    max_selecciones: int | None = None


@dataclass(frozen=True)
class CreateModifierInput:
    nombre: str
    precio_adicional: Decimal = Decimal("0")
    ingredient_id: uuid.UUID | None = None
    cantidad_ingrediente: Decimal | None = None


@dataclass(frozen=True)
class UpdateModifierInput:
    nombre: str | None = None
    precio_adicional: Decimal | None = None
    ingredient_id: uuid.UUID | None = None
    ingredient_id_provided: bool = False
    cantidad_ingrediente: Decimal | None = None
    cantidad_ingrediente_provided: bool = False
