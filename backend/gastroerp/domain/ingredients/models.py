"""
Modelo ORM de Ingredient — 10_MODULE_04_SPEC.md §D, 03_DATABASE.md §3.

Location-scoped, con `company_id` Y `location_id` explícitos (corrección
respecto al diseño de Fase 0, que lo proponía company-scoped) — mismo
patrón estructural que `CashRegister` (`domain/cash/models.py`), no el de
`KitchenStation`/`Table` (que solo llevan `location_id` e infieren la
empresa por join): la spec pide ambas columnas explícitas.

`stock_actual`/`costo_promedio_ponderado` son desnormalizados, actualizados
"con `SELECT FOR UPDATE` en la misma transacción del movimiento" (§D) — ese
movimiento (`inventory_movements`) es un caso de uso de un incremento
futuro (§K, Incremento 3), todavía no existe. En este incremento ambos
campos SIEMPRE nacen y quedan en `0`: no forman parte del CRUD (no son
editables desde `POST`/`PATCH /ingredients`) para no inventar un mecanismo
de ajuste manual de stock que la spec no define acá — ver
`application/ingredients/dto.py`. `stock_minimo` sí es editable: es un
umbral de alerta configurado por el usuario, no un saldo derivado de
movimientos.

Precisión `Numeric(12, 4)` para cantidades/costo unitario — mismo criterio
ya usado para `modifiers.cantidad_ingrediente` (única cantidad de
ingrediente ya existente en el schema), más decimales que el `Numeric(12,
2)` de columnas monetarias para no arrastrar error de redondeo en
promedios ponderados futuros.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, func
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
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_of_measure_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units_of_measure.id"), nullable=False, index=True
    )
    stock_actual: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=0)
    costo_promedio_ponderado: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False, default=0
    )
    stock_minimo: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=0)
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
