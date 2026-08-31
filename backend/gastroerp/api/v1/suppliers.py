"""Endpoints de proveedores (12_MODULE_05_SPEC.md v1.0 §D, §H, Incremento 1).
Company-scoped, CRUD estándar — mismo patrón que `api/v1/ingredients.py`."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.suppliers import use_cases
from gastroerp.application.suppliers.dto import CreateSupplierInput, UpdateSupplierInput
from gastroerp.core.security import require_permission
from gastroerp.domain.suppliers.models import Supplier
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/suppliers", tags=["suppliers"])


class SupplierCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    rut: str = Field(min_length=1, max_length=12)
    condiciones_pago: str | None = Field(default=None, max_length=255)


class SupplierUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    rut: str | None = Field(default=None, min_length=1, max_length=12)
    condiciones_pago: str | None = Field(default=None, max_length=255)


class SupplierResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    nombre: str
    rut: str
    condiciones_pago: str | None
    activo: bool

    @classmethod
    def from_model(cls, supplier: Supplier) -> "SupplierResponse":
        return cls(
            id=supplier.id,
            company_id=supplier.company_id,
            nombre=supplier.nombre,
            rut=supplier.rut,
            condiciones_pago=supplier.condiciones_pago,
            activo=supplier.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[SupplierResponse])
async def list_suppliers(
    auth: AuthContext = Depends(require_permission("suppliers.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[SupplierResponse]:
    suppliers, total = await use_cases.list_suppliers(
        session, auth, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[SupplierResponse.from_model(s) for s in suppliers], total=total)


@router.get("/{supplier_id}", response_model=SupplierResponse)
async def get_supplier(
    supplier_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("suppliers.view")),
    session: AsyncSession = Depends(get_db_session),
) -> SupplierResponse:
    supplier = await use_cases.get_supplier(session, auth, supplier_id)
    return SupplierResponse.from_model(supplier)


@router.post("", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("suppliers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> SupplierResponse:
    data = CreateSupplierInput(
        nombre=payload.nombre, rut=payload.rut, condiciones_pago=payload.condiciones_pago
    )
    supplier = await use_cases.create_supplier(session, auth, data, ip=_client_ip(request))
    return SupplierResponse.from_model(supplier)


@router.patch("/{supplier_id}", response_model=SupplierResponse)
async def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("suppliers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> SupplierResponse:
    data = UpdateSupplierInput(
        nombre=payload.nombre, rut=payload.rut, condiciones_pago=payload.condiciones_pago
    )
    supplier = await use_cases.update_supplier(
        session, auth, supplier_id, data, ip=_client_ip(request)
    )
    return SupplierResponse.from_model(supplier)


@router.post("/{supplier_id}/deactivate", response_model=SupplierResponse)
async def deactivate_supplier(
    supplier_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("suppliers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> SupplierResponse:
    supplier = await use_cases.deactivate_supplier(
        session, auth, supplier_id, ip=_client_ip(request)
    )
    return SupplierResponse.from_model(supplier)


@router.post("/{supplier_id}/activate", response_model=SupplierResponse)
async def activate_supplier(
    supplier_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("suppliers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> SupplierResponse:
    supplier = await use_cases.activate_supplier(
        session, auth, supplier_id, ip=_client_ip(request)
    )
    return SupplierResponse.from_model(supplier)
