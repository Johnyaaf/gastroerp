"""
Endpoints de gestión de usuarios (04_MODULE_01_SPEC.md §D.4, §G).
Solo traducen HTTP <-> application/users — el aislamiento por empresa/local y
las reglas de negocio viven en la capa application/.
"""

import uuid

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.users import use_cases
from gastroerp.application.users.dto import CreateUserInput, UpdateUserInput
from gastroerp.core.security import require_permission
from gastroerp.domain.users.models import User
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/users", tags=["users"])


class UserCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8)
    role_id: uuid.UUID
    location_ids: list[uuid.UUID] = Field(min_length=1)


class UserUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    role_id: uuid.UUID | None = None
    location_ids: list[uuid.UUID] | None = None


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=8)


class UserResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    role_id: uuid.UUID
    email: str
    nombre: str
    activo: bool
    location_ids: list[uuid.UUID]

    @classmethod
    def from_model(cls, user: User, location_ids: list[uuid.UUID]) -> "UserResponse":
        return cls(
            id=user.id,
            company_id=user.company_id,
            role_id=user.role_id,
            email=user.email,
            nombre=user.nombre,
            activo=user.activo,
            location_ids=location_ids,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[UserResponse])
async def list_users(
    auth: AuthContext = Depends(require_permission("users.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[UserResponse]:
    users, total = await use_cases.list_users(
        session, auth, limit=pagination.limit, offset=pagination.offset
    )
    location_map = await use_cases.get_location_ids_for_users(session, [u.id for u in users])
    return Page(
        items=[UserResponse.from_model(u, location_map[u.id]) for u in users], total=total
    )


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("users.view")),
    session: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    user = await use_cases.get_user(session, auth, user_id)
    location_map = await use_cases.get_location_ids_for_users(session, [user.id])
    return UserResponse.from_model(user, location_map[user.id])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("users.create")),
    session: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    data = CreateUserInput(
        nombre=payload.nombre,
        email=payload.email,
        password=payload.password,
        role_id=payload.role_id,
        location_ids=payload.location_ids,
    )
    user = await use_cases.create_user(session, auth, data, ip=_client_ip(request))
    return UserResponse.from_model(user, payload.location_ids)


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("users.edit")),
    session: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    data = UpdateUserInput(
        nombre=payload.nombre, role_id=payload.role_id, location_ids=payload.location_ids
    )
    user = await use_cases.update_user(session, auth, user_id, data, ip=_client_ip(request))
    if payload.location_ids is not None:
        location_ids = payload.location_ids
    else:
        location_map = await use_cases.get_location_ids_for_users(session, [user.id])
        location_ids = location_map[user.id]
    return UserResponse.from_model(user, location_ids)


@router.post("/{user_id}/deactivate", response_model=UserResponse)
async def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("users.deactivate")),
    session: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    user = await use_cases.deactivate_user(session, auth, user_id, ip=_client_ip(request))
    location_map = await use_cases.get_location_ids_for_users(session, [user.id])
    return UserResponse.from_model(user, location_map[user.id])


@router.post("/{user_id}/activate", response_model=UserResponse)
async def activate_user(
    user_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("users.deactivate")),
    session: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    user = await use_cases.activate_user(session, auth, user_id, ip=_client_ip(request))
    location_map = await use_cases.get_location_ids_for_users(session, [user.id])
    return UserResponse.from_model(user, location_map[user.id])


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    user_id: uuid.UUID,
    payload: ResetPasswordRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("users.reset_password")),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await use_cases.reset_password(
        session, auth, user_id, payload.new_password, ip=_client_ip(request)
    )
