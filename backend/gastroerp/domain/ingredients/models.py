"""
Modelos ORM de Ingredient e IngredientStock — 10_MODULE_04_SPEC.md v1.3 §D,
03_DATABASE.md §3.

**Corrección real post-Incremento 2** (v1.3): `Ingredient` pasó de
location-scoped (v1.0/v1.1, Incremento 1) a **company-scoped**. Motivo:
`recipes` es de empresa (una receta no cambia por local), pero
`recipe_items.ingredient_id` solo podía apuntar a la fila de UN local
específico mientras `ingredients` fuera location-scoped — rompiendo la
receta para cualquier otro local que vendiera el mismo producto. Se separa
la *definición* del ingrediente (empresa, esta tabla: nombre + unidad) del
*stock físico* (local, `IngredientStock`, nueva).

`IngredientStock.stock_actual`/`.costo_promedio_ponderado` son
desnormalizados, actualizados "con `SELECT FOR UPDATE` en la misma
transacción del movimiento" (§D) — ese movimiento (`inventory_movements`)
es un caso de uso de un incremento futuro (§K, Incremento 3), todavía no
existe. `stock_minimo` es editable (umbral de alerta configurado por
usuario), pero no vía este incremento tampoco: ver
`application/ingredients/use_cases.py` — este incremento (corrección de
diseño) solo agrega la tabla; su API de ajuste (§H, `PATCH
/ingredients/{id}/stocks/{location_id}`) queda para cuando exista un
consumidor real (Incremento 3), no se construye acá para no adelantar
alcance no pedido.

Precisión `Numeric(12, 4)` para cantidades/costo unitario — mismo criterio
ya usado para `modifiers.cantidad_ingrediente`, más decimales que el
`Numeric(12, 2)` de columnas monetarias para no arrastrar error de
redondeo en promedios ponderados futuros.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class Ingredient(Base):
    __tablename__ = "ingredients"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_of_measure_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units_of_measure.id"), nullable=False, index=True
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class IngredientStock(Base):
    __tablename__ = "ingredient_stocks"
    __table_args__ = (
        UniqueConstraint(
            "ingredient_id", "location_id", name="uq_ingredient_stocks_ingredient_location"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=False, index=True
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), nullable=False, index=True
    )
    stock_actual: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=0)
    costo_promedio_ponderado: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False, default=0
    )
    stock_minimo: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
