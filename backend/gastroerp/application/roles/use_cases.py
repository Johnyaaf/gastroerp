"""
Casos de uso de roles y matriz de permisos (04_MODULE_01_SPEC.md §D.5).

Regla dura: el rol ADMIN no es editable (04_MODULE_01_SPEC.md §D.5, para que
nadie pueda auto-bloquearse el acceso quitándose permisos a sí mismo).
"""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.permissions.catalog import PERMISSION_CODES
from gastroerp.domain.permissions.models import Permission, RolePermission
from gastroerp.domain.roles.models import Role

ADMIN_ROLE_CODE = "ADMIN"


async def _write_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    entidad_id: uuid.UUID,
    valor_anterior: dict,
    valor_nuevo: dict,
    ip: str | None,
) -> None:
    session.add(
        AuditLog(
            id=uuid.uuid4(),
            company_id=actor.company_id,
            usuario_id=actor.user_id,
            accion="role.permissions.update",
            modulo="core.roles",
            entidad="role",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _get_role_or_404(session: AsyncSession, actor: AuthContext, role_id: uuid.UUID) -> Role:
    role = await session.get(Role, role_id)
    if role is None or role.company_id != actor.company_id:
        raise NotFoundError("Rol no encontrado")
    return role


async def list_roles(
    session: AsyncSession, actor: AuthContext, *, limit: int, offset: int
) -> tuple[list[Role], int]:
    base_filter = Role.company_id == actor.company_id
    total = (
        await session.execute(select(func.count()).select_from(Role).where(base_filter))
    ).scalar_one()
    stmt = select(Role).where(base_filter).order_by(Role.nombre).limit(limit).offset(offset)
    result = await session.execute(stmt)
    return list(result.scalars().all()), total


async def get_role_permissions(
    session: AsyncSession, actor: AuthContext, role_id: uuid.UUID
) -> list[str]:
    role = await _get_role_or_404(session, actor, role_id)
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
    )
    codes = (await session.execute(stmt)).scalars().all()
    return sorted(codes)


async def update_role_permissions(
    session: AsyncSession,
    actor: AuthContext,
    role_id: uuid.UUID,
    permission_codes: list[str],
    ip: str | None = None,
) -> list[str]:
    role = await _get_role_or_404(session, actor, role_id)
    if role.code == ADMIN_ROLE_CODE:
        raise ValidationError("El rol ADMIN no puede modificarse")

    unknown_codes = set(permission_codes) - PERMISSION_CODES
    if unknown_codes:
        raise ValidationError(f"Permisos desconocidos: {sorted(unknown_codes)}")

    before = await get_role_permissions(session, actor, role_id)

    permission_rows = (
        await session.execute(select(Permission).where(Permission.code.in_(permission_codes)))
    ).scalars().all()

    await session.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    for perm in permission_rows:
        session.add(RolePermission(id=uuid.uuid4(), role_id=role.id, permission_id=perm.id))

    after = sorted(p.code for p in permission_rows)
    await _write_audit(
        session,
        actor,
        entidad_id=role.id,
        valor_anterior={"permissions": before},
        valor_nuevo={"permissions": after},
        ip=ip,
    )
    await session.commit()
    return after
