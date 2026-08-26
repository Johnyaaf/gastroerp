"""
Modelos ORM de CashRegister, CashSession, CashMovement y Payment —
08_MODULE_03_CAJA_SPEC.md §D.

`cash_sessions` y `cash_movements` no llevan `company_id`/`location_id`
propios (a diferencia de `orders`) porque §D no los documenta como campos de
esas tablas — el aislamiento multi-tenant/por-local se resuelve uniendo con
`cash_registers` (que sí los tiene), mismo criterio ya usado para
`order_items` (aislado vía `orders`, no con columnas propias). `payments`
tampoco los lleva — se aísla vía `order_id` (que sí es company/location
scoped).

Ningún campo `estado`/flag de "turno abierto" vive en `cash_registers` — la
regla "no dos turnos abiertos en la misma caja" (§D) es una condición sobre
las FILAS HIJAS de `cash_sessions`, no sobre la fila padre. Ver
`application/cash/use_cases.py::open_cash_session` para cómo se protege esa
condición bajo concurrencia real sin ese campo.

`payments.monto_recibido`/`vuelto` son NULLABLE a nivel de schema (§D) pero
`application/cash/payments.py::register_payment` siempre los completa,
incluso para medios no efectivo (`monto_recibido = monto`, `vuelto = 0`,
§F.4) — nunca los deja NULL en la práctica, la nulabilidad es solo
defensiva/genérica de la columna.

`payments.propina` (gap real cerrado antes del frontend de Caja, ver
08_MODULE_03_CAJA_SPEC.md §F.4b): monto de propina de ESE pago,
independiente de `monto`/`monto_recibido`/`vuelto` — nunca participa del
cuadre de la orden (`SUM(payments.monto)` sigue exactamente igual) ni del
arqueo de caja (`cash_sessions.efectivo_esperado` sigue sumando solo
`payments.monto` en efectivo, decisión explícita del Product Owner: la
propina no es responsabilidad del cajón). `orders.propina_total` es la
sumatoria de `payments.propina` de los pagos activos (`anulado = false`)
de esa orden, recalculada en cada alta/anulación de pago — mismo patrón
que `orders.total` vía `_recalculate_total` en Módulo 02.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class CashRegister(Base):
    __tablename__ = "cash_registers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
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


class CashSession(Base):
    __tablename__ = "cash_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    cash_register_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cash_registers.id"), nullable=False, index=True
    )
    usuario_apertura_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    fondo_inicial: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    abierta_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    cerrada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    usuario_cierre_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    # Calculados server-side al cerrar (§F.7) — NULL mientras el turno sigue
    # abierto, nunca confiados a un valor enviado por el cliente.
    efectivo_esperado: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    efectivo_contado: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    diferencia: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="abierta")


class CashMovement(Base):
    __tablename__ = "cash_movements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    cash_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cash_sessions.id"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, index=True
    )
    cash_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cash_sessions.id"), nullable=False, index=True
    )
    payment_method_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_methods.id"), nullable=False, index=True
    )
    pos_terminal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pos_terminals.id"), nullable=True, index=True
    )
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    monto_recibido: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    vuelto: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    propina: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    numero_operacion: Mapped[str | None] = mapped_column(String(100), nullable=True)
    codigo_autorizacion: Mapped[str | None] = mapped_column(String(100), nullable=True)
    referencia_transferencia: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cancellation_reason_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cancellation_reasons.id"), nullable=True
    )
    cancelacion_detalle: Mapped[str | None] = mapped_column(Text, nullable=True)
    anulado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    anulado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anulado_por: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
