"""
Tests del backfill de permisos de ADMIN (02_ARCHITECTURE.md §3, deuda
técnica de los Incrementos 2 y 3 del Módulo 01: ninguna migración anterior
sincronizó los permisos nuevos al ADMIN de empresas ya existentes).

Simula el hueco histórico borrando manualmente filas de `role_permissions`
del rol ADMIN después de un seed normal (que sí asigna el catálogo completo
vigente hoy) — así se puede probar `backfill_admin_permissions` de forma
determinística sin depender de una migración vieja real.
"""

import uuid

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES
from gastroerp.domain.permissions.models import Permission, RolePermission
from gastroerp.infrastructure.db.seed import backfill_admin_permissions
from tests.conftest import make_company, seed_company


async def _admin_permission_codes(db_session: AsyncSession, admin_role_id: uuid.UUID) -> set[str]:
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == admin_role_id)
    )
    return set((await db_session.execute(stmt)).scalars().all())


async def _admin_role_permission_row_count(db_session: AsyncSession, admin_role_id: uuid.UUID) -> int:
    stmt = select(func.count()).select_from(RolePermission).where(RolePermission.role_id == admin_role_id)
    return (await db_session.execute(stmt)).scalar_one()


@pytest.mark.asyncio
async def test_backfill_restaura_permisos_faltantes_del_admin(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    roles = await seed_company(db_session, company)
    admin_role_id = roles["ADMIN"].id

    # Simula el hueco histórico: dos permisos "perdidos" del ADMIN.
    missing_codes = ["orders.create", "modifier_groups.manage"]
    missing_permission_ids = (
        await db_session.execute(select(Permission.id).where(Permission.code.in_(missing_codes)))
    ).scalars().all()
    await db_session.execute(
        delete(RolePermission).where(
            RolePermission.role_id == admin_role_id,
            RolePermission.permission_id.in_(missing_permission_ids),
        )
    )
    await db_session.flush()

    codes_before = await _admin_permission_codes(db_session, admin_role_id)
    assert "orders.create" not in codes_before
    assert "modifier_groups.manage" not in codes_before

    await backfill_admin_permissions(db_session)

    codes_after = await _admin_permission_codes(db_session, admin_role_id)
    assert codes_after == set(PERMISSION_CODES)


@pytest.mark.asyncio
async def test_backfill_es_idempotente_no_duplica_filas(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    roles = await seed_company(db_session, company)
    admin_role_id = roles["ADMIN"].id

    await backfill_admin_permissions(db_session)
    count_after_first = await _admin_role_permission_row_count(db_session, admin_role_id)

    await backfill_admin_permissions(db_session)
    count_after_second = await _admin_role_permission_row_count(db_session, admin_role_id)

    assert count_after_first == len(PERMISSION_CODES)
    assert count_after_second == count_after_first


@pytest.mark.asyncio
async def test_backfill_cubre_todas_las_empresas_sin_afectar_a_las_que_ya_estan_completas(
    db_session: AsyncSession,
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    roles_a = await seed_company(db_session, company_a)
    company_b = await make_company(db_session, razon_social="Empresa B")
    roles_b = await seed_company(db_session, company_b)

    orders_create_id = (
        await db_session.execute(select(Permission.id).where(Permission.code == "orders.create"))
    ).scalar_one()
    await db_session.execute(
        delete(RolePermission).where(
            RolePermission.role_id == roles_a["ADMIN"].id,
            RolePermission.permission_id == orders_create_id,
        )
    )
    await db_session.flush()

    count_b_before = await _admin_role_permission_row_count(db_session, roles_b["ADMIN"].id)

    await backfill_admin_permissions(db_session)

    codes_a_after = await _admin_permission_codes(db_session, roles_a["ADMIN"].id)
    assert "orders.create" in codes_a_after
    assert codes_a_after == set(PERMISSION_CODES)

    count_b_after = await _admin_role_permission_row_count(db_session, roles_b["ADMIN"].id)
    assert count_b_after == count_b_before
