"""
AuthContext: identidad y autorización del usuario autenticado, resuelta
siempre fresca contra la base de datos en cada request.

Decisión CERRADA por el Product Owner: el JWT solo identifica al usuario
(`sub`). Company, rol, permisos y locales autorizados se resuelven aquí,
server-side, para que un cambio de rol, de permisos o de locales asignados
tenga efecto inmediato sin depender de que el token expire.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.errors import AuthenticationError
from gastroerp.domain.permissions.models import Permission, RolePermission
from gastroerp.domain.roles.models import Role
from gastroerp.domain.users.models import User, UserLocation


@dataclass(frozen=True)
class AuthContext:
    user_id: uuid.UUID
    email: str
    company_id: uuid.UUID
    role_id: uuid.UUID
    role_code: str
    permission_codes: frozenset[str]
    location_ids: frozenset[uuid.UUID]

    @property
    def is_admin(self) -> bool:
        return self.role_code == "ADMIN"

    def has_permission(self, code: str) -> bool:
        return code in self.permission_codes

    def can_access_location(self, location_id: uuid.UUID) -> bool:
        """
        ADMIN accede a cualquier local de su empresa (el llamador debe validar
        por separado que el local pertenece a la misma empresa). Otros roles
        solo acceden a los locales presentes en user_locations.
        """
        return self.is_admin or location_id in self.location_ids


async def load_auth_context(session: AsyncSession, user_id: uuid.UUID) -> AuthContext:
    user = await session.get(User, user_id)
    if user is None or not user.activo:
        raise AuthenticationError("Usuario inválido o desactivado")

    role = await session.get(Role, user.role_id)
    if role is None:
        raise AuthenticationError("Rol del usuario inválido")

    permission_codes_stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
    )
    permission_codes = frozenset(
        (await session.execute(permission_codes_stmt)).scalars().all()
    )

    location_ids_stmt = select(UserLocation.location_id).where(UserLocation.user_id == user.id)
    location_ids = frozenset((await session.execute(location_ids_stmt)).scalars().all())

    return AuthContext(
        user_id=user.id,
        email=user.email,
        company_id=user.company_id,
        role_id=role.id,
        role_code=role.code,
        permission_codes=permission_codes,
        location_ids=location_ids,
    )
