"""
Endpoints de autenticación. Solo traducen HTTP <-> casos de uso de
application/auth — ninguna regla de negocio vive aquí.
"""

import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.auth.login import login as login_use_case
from gastroerp.application.auth.logout import logout as logout_use_case
from gastroerp.application.auth.me import get_me
from gastroerp.application.auth.refresh import refresh_access_token
from gastroerp.core.security import get_current_auth_context
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class MeUserResponse(BaseModel):
    id: uuid.UUID
    nombre: str
    email: str
    activo: bool


class MeCompanyResponse(BaseModel):
    id: uuid.UUID
    razon_social: str


class MeRoleResponse(BaseModel):
    id: uuid.UUID
    code: str
    nombre: str


class MeLocationResponse(BaseModel):
    id: uuid.UUID
    nombre: str


class MeResponse(BaseModel):
    user: MeUserResponse
    company: MeCompanyResponse
    role: MeRoleResponse
    locations: list[MeLocationResponse]
    is_admin: bool
    permissions: list[str]


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest, session: AsyncSession = Depends(get_db_session)
) -> TokenResponse:
    access_token, refresh_token = await login_use_case(session, payload.email, payload.password)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest, session: AsyncSession = Depends(get_db_session)
) -> TokenResponse:
    access_token, refresh_token = await refresh_access_token(session, payload.refresh_token)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest, session: AsyncSession = Depends(get_db_session)
) -> None:
    await logout_use_case(session, payload.refresh_token)


@router.get("/me", response_model=MeResponse)
async def me(
    auth: AuthContext = Depends(get_current_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> MeResponse:
    result = await get_me(session, auth)
    return MeResponse(
        user=MeUserResponse(
            id=result.user.id,
            nombre=result.user.nombre,
            email=result.user.email,
            activo=result.user.activo,
        ),
        company=MeCompanyResponse(id=result.company.id, razon_social=result.company.razon_social),
        role=MeRoleResponse(id=result.role.id, code=result.role.code, nombre=result.role.nombre),
        locations=[MeLocationResponse(id=loc.id, nombre=loc.nombre) for loc in result.locations],
        is_admin=result.is_admin,
        permissions=result.permissions,
    )
