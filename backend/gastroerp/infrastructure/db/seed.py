"""
Seed idempotente de roles, permisos y presets de role_permissions.

Requerido por la autorización del Incremento 1: "El seed debe ser
idempotente/reproducible". Se puede ejecutar múltiples veces sin duplicar
filas (usa upsert `ON CONFLICT DO NOTHING` sobre las mismas constraints
UNIQUE del esquema).

Uso:
    await seed_permissions_catalog(session)          # una vez, catálogo global
    await seed_company_roles_and_permissions(session, company_id)  # por empresa

Deuda técnica anotada en la entrega: este seed no se dispara automáticamente
todavía al crear una empresa, porque el Incremento 1 no incluye un endpoint de
creación de empresas (fuera del alcance autorizado). Cuando exista ese
endpoint, debe llamar a `seed_company_roles_and_permissions` dentro de la
misma transacción de creación.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.cancellation_reasons.catalog import CANCELLATION_REASONS_CATALOG
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.permissions.catalog import (
    PERMISSIONS_CATALOG,
    ROLE_PERMISSION_PRESETS,
    SYSTEM_ROLES,
)
from gastroerp.domain.permissions.models import Permission, RolePermission
from gastroerp.domain.roles.models import Role


async def seed_cancellation_reasons(session: AsyncSession) -> None:
    for reason in CANCELLATION_REASONS_CATALOG:
        stmt = (
            pg_insert(CancellationReason)
            .values(id=uuid.uuid4(), codigo=reason.codigo, nombre=reason.nombre)
            .on_conflict_do_nothing(index_elements=["codigo"])
        )
        await session.execute(stmt)
    await session.flush()


async def seed_permissions_catalog(session: AsyncSession) -> None:
    for perm in PERMISSIONS_CATALOG:
        stmt = (
            pg_insert(Permission)
            .values(
                id=uuid.uuid4(),
                code=perm.code,
                modulo=perm.modulo,
                descripcion=perm.descripcion,
            )
            .on_conflict_do_nothing(index_elements=["code"])
        )
        await session.execute(stmt)
    await session.flush()


async def seed_company_roles_and_permissions(session: AsyncSession, company_id: uuid.UUID) -> None:
    await seed_permissions_catalog(session)

    permission_rows = (await session.execute(select(Permission))).scalars().all()
    permission_id_by_code = {p.code: p.id for p in permission_rows}

    for code, nombre in SYSTEM_ROLES:
        stmt = (
            pg_insert(Role)
            .values(
                id=uuid.uuid4(),
                company_id=company_id,
                code=code,
                nombre=nombre,
                is_system=True,
            )
            .on_conflict_do_nothing(index_elements=["company_id", "code"])
        )
        await session.execute(stmt)
    await session.flush()

    role_rows = (
        await session.execute(select(Role).where(Role.company_id == company_id))
    ).scalars().all()
    role_id_by_code = {r.code: r.id for r in role_rows}

    for role_code, permission_codes in ROLE_PERMISSION_PRESETS.items():
        role_id = role_id_by_code[role_code]
        for perm_code in permission_codes:
            stmt = (
                pg_insert(RolePermission)
                .values(
                    id=uuid.uuid4(),
                    role_id=role_id,
                    permission_id=permission_id_by_code[perm_code],
                )
                .on_conflict_do_nothing(index_elements=["role_id", "permission_id"])
            )
            await session.execute(stmt)
    await session.flush()
