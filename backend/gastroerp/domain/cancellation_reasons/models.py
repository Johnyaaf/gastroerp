"""
Modelo ORM de CancellationReason — 03_DATABASE.md §7.

Catálogo GLOBAL (no lleva company_id, igual que `permissions`): son motivos
de cancelación fijos del sistema, sembrados una sola vez. 04_MODULE_01_SPEC.md
§B lo menciona en el alcance del módulo pero no tiene pantalla (§D), permisos
(§I) ni endpoints (§G) propios — a diferencia del resto de catálogos de este
incremento. Por eso este incremento solo implementa el modelo, el seed y un
endpoint de lectura; no hay creación/edición vía API (deuda técnica anotada
en la entrega, pendiente de una spec de pantalla dedicada).
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class CancellationReason(Base):
    __tablename__ = "cancellation_reasons"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    codigo: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
