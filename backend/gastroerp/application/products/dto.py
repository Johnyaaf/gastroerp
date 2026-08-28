import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CreateProductInput:
    nombre: str
    sku: str
    category_id: uuid.UUID
    precio_venta: Decimal
    kitchen_station_id: uuid.UUID | None = None
    requiere_preparacion: bool = True
    tiene_receta: bool = False


@dataclass(frozen=True)
class UpdateProductInput:
    nombre: str | None = None
    sku: str | None = None
    category_id: uuid.UUID | None = None
    precio_venta: Decimal | None = None
    kitchen_station_id: uuid.UUID | None = None
    kitchen_station_id_provided: bool = False
    requiere_preparacion: bool | None = None
    tiene_receta: bool | None = None


@dataclass(frozen=True)
class CreateProductVariantInput:
    nombre: str
    precio_venta_override: Decimal | None = None
    sku: str | None = None
    kitchen_station_id: uuid.UUID | None = None


@dataclass(frozen=True)
class UpdateProductVariantInput:
    nombre: str | None = None
    precio_venta_override: Decimal | None = None
    precio_venta_override_provided: bool = False
    sku: str | None = None
    kitchen_station_id: uuid.UUID | None = None
    kitchen_station_id_provided: bool = False
    recipe_id: uuid.UUID | None = None
    recipe_id_provided: bool = False
