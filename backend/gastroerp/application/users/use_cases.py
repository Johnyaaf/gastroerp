"""
Casos de uso de gestión de usuarios (04_MODULE_01_SPEC.md §D.4, §F, §I).

Reglas de aislamiento aplicadas en TODAS las operaciones (nunca solo en el
frontend, ver autorización Incremento 1):
- Nunca se puede ver ni modificar un usuario de otra empresa: se responde
  como si no existiera (`NotFoundError` -> 404 en la capa api/).
- Un GERENTE solo puede ver/administrar usuarios que comparten al menos un
  local autorizado con él (`ForbiddenError` -> 403).
- Un GERENTE nunca puede asignar el rol ADMIN, ni asignar un local que él
  mismo no tenga autorizado.
- Ningún usuario puede quedar sin al menos un local autorizado.
"""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.users.dto import CreateUserInput, UpdateUserInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.roles.models import Role
from gastroerp.domain.users.models import User, UserLocation
from gastroerp.infrastructure.security.password import hash_password

MIN_PASSWORD_LENGTH = 8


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
            modulo="core.users",
            entidad="user",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _resolve_and_validate_role(
    session: AsyncSession, actor: AuthContext, role_id: uuid.UUID
) -> Role:
    role = await session.get(Role, role_id)
    if role is None or role.company_id != actor.company_id:
        raise NotFoundError("Rol no encontrado")
    if actor.role_code == "GERENTE" and role.code == "ADMIN":
        raise ForbiddenError("Un GERENTE no puede asignar el rol ADMIN")
    return role


async def _resolve_and_validate_locations(
    session: AsyncSession, actor: AuthContext, location_ids: list[uuid.UUID]
) -> list[Location]:
    if not location_ids:
        raise ValidationError("Debe asignar al menos un local")

    unique_ids = set(location_ids)
    locations = (
        await session.execute(select(Location).where(Location.id.in_(unique_ids)))
    ).scalars().all()

    found_ids = {loc.id for loc in locations}
    if found_ids != unique_ids:
        raise NotFoundError("Local no encontrado")

    for loc in locations:
        if loc.company_id != actor.company_id:
            raise NotFoundError("Local no encontrado")
        if actor.role_code == "GERENTE" and loc.id not in actor.location_ids:
            raise ForbiddenError("No puede asignar un local que no tiene autorizado")

    return locations


def _assert_gerente_scope(actor: AuthContext, target_location_ids: set[uuid.UUID]) -> None:
    if actor.is_admin:
        return
    if actor.role_code == "GERENTE" and target_location_ids & actor.location_ids:
        return
    raise ForbiddenError("No tiene acceso a este usuario")


async def _get_user_location_ids(session: AsyncSession, user_id: uuid.UUID) -> set[uuid.UUID]:
    stmt = select(UserLocation.location_id).where(UserLocation.user_id == user_id)
    return set((await session.execute(stmt)).scalars().all())


async def get_location_ids_for_users(
    session: AsyncSession, user_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    """Mapa user_id -> location_ids en una sola query, para exponer los
    locales autorizados en UserResponse (list y detail) sin N+1. Necesario
    para que el frontend pueda precargar el multi-select de "locales
    autorizados" al editar un usuario — antes de esto, `location_ids` solo
    se podía escribir, nunca leer de vuelta."""
    result: dict[uuid.UUID, list[uuid.UUID]] = {uid: [] for uid in user_ids}
    if not user_ids:
        return result
    stmt = select(UserLocation.user_id, UserLocation.location_id).where(
        UserLocation.user_id.in_(user_ids)
    )
    for user_id, location_id in (await session.execute(stmt)).all():
        result[user_id].append(location_id)
    return result


async def create_user(
    session: AsyncSession, actor: AuthContext, data: CreateUserInput, ip: str | None = None
) -> User:
    role = await _resolve_and_validate_role(session, actor, data.role_id)
    await _resolve_and_validate_locations(session, actor, data.location_ids)

    existing = (
        await session.execute(
            select(User).where(User.company_id == actor.company_id, User.email == data.email)
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("Este email ya está registrado")

    if len(data.password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres"
        )

    user = User(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        role_id=role.id,
        email=data.email,
        password_hash=hash_password(data.password),
        nombre=data.nombre,
        activo=True,
    )
    session.add(user)
    await session.flush()

    for location_id in set(data.location_ids):
        session.add(UserLocation(id=uuid.uuid4(), user_id=user.id, location_id=location_id))

    await _write_audit(
        session,
        actor,
        accion="user.create",
        entidad_id=user.id,
        valor_anterior=None,
        valor_nuevo={
            "nombre": user.nombre,
            "email": user.email,
            "role_id": str(role.id),
            "location_ids": [str(i) for i in data.location_ids],
        },
        ip=ip,
    )
    await session.commit()
    return user


async def list_users(
    session: AsyncSession, actor: AuthContext, *, limit: int, offset: int
) -> tuple[list[User], int]:
    stmt = select(User).where(User.company_id == actor.company_id)
    count_stmt = select(func.count(func.distinct(User.id))).select_from(User).where(
        User.company_id == actor.company_id
    )

    if actor.role_code == "GERENTE":
        stmt = (
            stmt.join(UserLocation, UserLocation.user_id == User.id)
            .where(UserLocation.location_id.in_(actor.location_ids))
            .distinct()
        )
        count_stmt = count_stmt.join(UserLocation, UserLocation.user_id == User.id).where(
            UserLocation.location_id.in_(actor.location_ids)
        )

    total = (await session.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(User.nombre).limit(limit).offset(offset)
    result = await session.execute(stmt)
    return list(result.scalars().all()), total


async def get_user(session: AsyncSession, actor: AuthContext, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if user is None or user.company_id != actor.company_id:
        raise NotFoundError("Usuario no encontrado")

    target_location_ids = await _get_user_location_ids(session, user.id)
    _assert_gerente_scope(actor, target_location_ids)
    return user


async def update_user(
    session: AsyncSession,
    actor: AuthContext,
    user_id: uuid.UUID,
    data: UpdateUserInput,
    ip: str | None = None,
) -> User:
    user = await get_user(session, actor, user_id)
    valor_anterior: dict = {"nombre": user.nombre, "role_id": str(user.role_id)}

    if data.role_id is not None:
        role = await _resolve_and_validate_role(session, actor, data.role_id)
        user.role_id = role.id

    if data.nombre is not None:
        user.nombre = data.nombre

    if data.location_ids is not None:
        await _resolve_and_validate_locations(session, actor, data.location_ids)
        await session.execute(delete(UserLocation).where(UserLocation.user_id == user.id))
        for location_id in set(data.location_ids):
            session.add(UserLocation(id=uuid.uuid4(), user_id=user.id, location_id=location_id))
        valor_anterior["location_ids"] = sorted(
            str(i) for i in await _get_user_location_ids(session, user.id)
        )

    valor_nuevo = {"nombre": user.nombre, "role_id": str(user.role_id)}
    if data.location_ids is not None:
        valor_nuevo["location_ids"] = sorted(str(i) for i in data.location_ids)

    await _write_audit(
        session,
        actor,
        accion="user.update",
        entidad_id=user.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return user


async def deactivate_user(
    session: AsyncSession, actor: AuthContext, user_id: uuid.UUID, ip: str | None = None
) -> User:
    user = await get_user(session, actor, user_id)
    user.activo = False
    await _write_audit(
        session,
        actor,
        accion="user.deactivate",
        entidad_id=user.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return user


async def activate_user(
    session: AsyncSession, actor: AuthContext, user_id: uuid.UUID, ip: str | None = None
) -> User:
    user = await get_user(session, actor, user_id)
    user.activo = True
    await _write_audit(
        session,
        actor,
        accion="user.activate",
        entidad_id=user.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return user


async def reset_password(
    session: AsyncSession,
    actor: AuthContext,
    user_id: uuid.UUID,
    new_password: str,
    ip: str | None = None,
) -> None:
    user = await get_user(session, actor, user_id)
    if len(new_password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres"
        )
    user.password_hash = hash_password(new_password)
    # Nunca se registra la contraseña (ni antes ni después) en audit_logs.
    await _write_audit(
        session,
        actor,
        accion="user.reset_password",
        entidad_id=user.id,
        valor_anterior=None,
        valor_nuevo=None,
        ip=ip,
    )
    await session.commit()
