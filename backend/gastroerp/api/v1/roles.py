"""
Endpoints de roles y matriz de permisos (04_MODULE_01_SPEC.md §D.5, §G).
"""

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.roles import use_cases
from gastroerp.core.security import require_permission
from gastroerp.domain.roles.models import Role
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/roles", tags=["roles"])


class RoleResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    code: str
    nombre: str

    @classmethod
    def from_model(cls, role: Role) -> "RoleResponse":
        return cls(id=role.id, company_id=role.company_id, code=role.code, nombre=role.nombre)


class RolePermissionsResponse(BaseModel):
    permissions: list[str]


class RolePermissionsUpdateRequest(BaseModel):
    permissions: list[str]


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[RoleResponse])
async def list_roles(
    auth: AuthContext = Depends(require_permission("roles.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[RoleResponse]:
    roles, total = await use_cases.list_roles(
        session, auth, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[RoleResponse.from_model(r) for r in roles], total=total)


@router.get("/{role_id}/permissions", response_model=RolePermissionsResponse)
async def get_role_permissions(
    role_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("roles.view")),
    session: AsyncSession = Depends(get_db_session),
) -> RolePermissionsResponse:
    codes = await use_cases.get_role_permissions(session, auth, role_id)
    return RolePermissionsResponse(permissions=codes)


@router.patch("/{role_id}/permissions", response_model=RolePermissionsResponse)
async def update_role_permissions(
    role_id: uuid.UUID,
    payload: RolePermissionsUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("roles.manage_permissions")),
    session: AsyncSession = Depends(get_db_session),
) -> RolePermissionsResponse:
    codes = await use_cases.update_role_permissions(
        session, auth, role_id, payload.permissions, ip=_client_ip(request)
    )
    return RolePermissionsResponse(permissions=codes)
