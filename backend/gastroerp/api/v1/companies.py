"""Endpoints de empresa (04_MODULE_01_SPEC.md §D.2, §G)."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.companies import use_cases
from gastroerp.application.companies.use_cases import UpdateCompanyInput
from gastroerp.core.security import require_permission
from gastroerp.domain.companies.models import Company
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/company", tags=["company"])


class CompanyUpdateRequest(BaseModel):
    razon_social: str | None = Field(default=None, min_length=1, max_length=255)
    rut: str | None = None
    nombre_comercial: str | None = None
    activo: bool | None = None


class CompanyResponse(BaseModel):
    id: str
    razon_social: str
    rut: str
    nombre_comercial: str | None
    plan: str
    activo: bool

    @classmethod
    def from_model(cls, company: Company) -> "CompanyResponse":
        return cls(
            id=str(company.id),
            razon_social=company.razon_social,
            rut=company.rut,
            nombre_comercial=company.nombre_comercial,
            plan=company.plan,
            activo=company.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=CompanyResponse)
async def get_company(
    auth: AuthContext = Depends(require_permission("company.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CompanyResponse:
    company = await use_cases.get_company(session, auth)
    return CompanyResponse.from_model(company)


@router.patch("", response_model=CompanyResponse)
async def update_company(
    payload: CompanyUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("company.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CompanyResponse:
    data = UpdateCompanyInput(
        razon_social=payload.razon_social,
        rut=payload.rut,
        nombre_comercial=payload.nombre_comercial,
        activo=payload.activo,
    )
    company = await use_cases.update_company(session, auth, data, ip=_client_ip(request))
    return CompanyResponse.from_model(company)
