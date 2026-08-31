"""
Casos de uso de proveedores (12_MODULE_05_SPEC.md v1.0 §D, §H, Incremento 1).

Company-scoped, CRUD estándar — mismo patrón que
`application/ingredients/use_cases.py`. `rut` reutiliza el validador de
dígito verificador módulo 11 ya usado por `companies`
(`gastroerp.domain.companies.validators.is_valid_rut`), sin duplicar el
algoritmo.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.suppliers.dto import CreateSupplierInput, UpdateSupplierInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.companies.validators import is_valid_rut
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.suppliers.models import Supplier


async def _write_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    accion: str,
    entidad_id: uuid.UUID,
    valor_anterior: dict | None,
    valor_nuevo: dict | None,
    ip: str | None,
) -> None:
    session.add(
        AuditLog(
            id=uuid.uuid4(),
            company_id=actor.company_id,
            usuario_id=actor.user_id,
            accion=accion,
            modulo="purchasing.suppliers",
            entidad="supplier",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _get_supplier_or_404(
    session: AsyncSession, actor: AuthContext, supplier_id: uuid.UUID
) -> Supplier:
    supplier = await session.get(Supplier, supplier_id)
    if supplier is None or supplier.company_id != actor.company_id:
        raise NotFoundError("Proveedor no encontrado")
    return supplier


def _validate_rut(rut: str) -> None:
    if not is_valid_rut(rut):
        raise ValidationError("RUT inválido")


async def list_suppliers(
    session: AsyncSession,
    actor: AuthContext,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Supplier], int]:
    base_filter = Supplier.company_id == actor.company_id
    total = (
        await session.execute(select(func.count()).select_from(Supplier).where(base_filter))
    ).scalar_one()
    stmt = select(Supplier).where(base_filter).order_by(Supplier.nombre).limit(limit).offset(offset)
    return list((await session.execute(stmt)).scalars().all()), total


async def get_supplier(session: AsyncSession, actor: AuthContext, supplier_id: uuid.UUID) -> Supplier:
    return await _get_supplier_or_404(session, actor, supplier_id)


async def create_supplier(
    session: AsyncSession, actor: AuthContext, data: CreateSupplierInput, ip: str | None = None
) -> Supplier:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    _validate_rut(data.rut)

    supplier = Supplier(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        nombre=data.nombre,
        rut=data.rut,
        condiciones_pago=data.condiciones_pago,
        activo=True,
    )
    session.add(supplier)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="supplier.create",
        entidad_id=supplier.id,
        valor_anterior=None,
        valor_nuevo={"nombre": supplier.nombre, "rut": supplier.rut},
        ip=ip,
    )
    await session.commit()
    return supplier


async def update_supplier(
    session: AsyncSession,
    actor: AuthContext,
    supplier_id: uuid.UUID,
    data: UpdateSupplierInput,
    ip: str | None = None,
) -> Supplier:
    supplier = await _get_supplier_or_404(session, actor, supplier_id)
    valor_anterior = {
        "nombre": supplier.nombre,
        "rut": supplier.rut,
        "condiciones_pago": supplier.condiciones_pago,
    }

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        supplier.nombre = data.nombre
    if data.rut is not None:
        _validate_rut(data.rut)
        supplier.rut = data.rut
    if data.condiciones_pago is not None:
        supplier.condiciones_pago = data.condiciones_pago

    valor_nuevo = {
        "nombre": supplier.nombre,
        "rut": supplier.rut,
        "condiciones_pago": supplier.condiciones_pago,
    }
    await _write_audit(
        session,
        actor,
        accion="supplier.update",
        entidad_id=supplier.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return supplier


async def deactivate_supplier(
    session: AsyncSession, actor: AuthContext, supplier_id: uuid.UUID, ip: str | None = None
) -> Supplier:
    supplier = await _get_supplier_or_404(session, actor, supplier_id)
    supplier.activo = False
    await _write_audit(
        session,
        actor,
        accion="supplier.deactivate",
        entidad_id=supplier.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return supplier


async def activate_supplier(
    session: AsyncSession, actor: AuthContext, supplier_id: uuid.UUID, ip: str | None = None
) -> Supplier:
    supplier = await _get_supplier_or_404(session, actor, supplier_id)
    supplier.activo = True
    await _write_audit(
        session,
        actor,
        accion="supplier.activate",
        entidad_id=supplier.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return supplier
