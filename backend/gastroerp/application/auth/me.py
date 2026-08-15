"""
Caso de uso de `GET /auth/me`: contexto autenticado completo para que el
frontend no tenga que duplicar lógica de RBAC ni volver a resolver permisos
por su cuenta.

Los permisos y locales autorizados se leen de `AuthContext`, que ya los
resuelve server-side en cada request contra `role_permissions`/`user_locations`
(Incremento 1) — el JWT nunca los contiene, así que este endpoint es la única
fuente de verdad para el frontend sobre "qué puede hacer este usuario ahora".
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.domain.companies.models import Company
from gastroerp.domain.locations.models import Location
from gastroerp.domain.roles.models import Role
from gastroerp.domain.users.models import User, UserLocation


@dataclass(frozen=True)
class MeLocation:
    id: uuid.UUID
    nombre: str


@dataclass(frozen=True)
class MeResult:
    user: User
    company: Company
    role: Role
    locations: list[MeLocation]
    permissions: list[str]
    is_admin: bool


async def get_me(session: AsyncSession, auth: AuthContext) -> MeResult:
    user = await session.get(User, auth.user_id)
    company = await session.get(Company, auth.company_id)
    role = await session.get(Role, auth.role_id)

    locations_stmt = (
        select(Location)
        .join(UserLocation, UserLocation.location_id == Location.id)
        .where(UserLocation.user_id == auth.user_id)
    )
    location_rows = (await session.execute(locations_stmt)).scalars().all()

    assert user is not None and company is not None and role is not None

    return MeResult(
        user=user,
        company=company,
        role=role,
        locations=[MeLocation(id=loc.id, nombre=loc.nombre) for loc in location_rows],
        permissions=sorted(auth.permission_codes),
        is_admin=auth.is_admin,
    )
