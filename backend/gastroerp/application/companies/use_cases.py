"""
Casos de uso de empresa (04_MODULE_01_SPEC.md §D.2). Una sola empresa por
instalación en el MVP: no hay `company_id` en los endpoints, siempre se
opera sobre `actor.company_id`.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.companies.models import Company
from gastroerp.domain.companies.validators import is_valid_rut
from gastroerp.domain.errors import NotFoundError, ValidationError


@dataclass(frozen=True)
class UpdateCompanyInput:
    razon_social: str | None = None
    rut: str | None = None
    nombre_comercial: str | None = None
    activo: bool | None = None


async def get_company(session: AsyncSession, actor: AuthContext) -> Company:
    company = await session.get(Company, actor.company_id)
    if company is None:
        raise NotFoundError("Empresa no encontrada")
    return company


async def update_company(
    session: AsyncSession, actor: AuthContext, data: UpdateCompanyInput, ip: str | None = None
) -> Company:
    company = await get_company(session, actor)
    valor_anterior = {
        "razon_social": company.razon_social,
        "rut": company.rut,
        "nombre_comercial": company.nombre_comercial,
        "activo": company.activo,
    }

    if data.razon_social is not None:
        if not data.razon_social.strip():
            raise ValidationError("La razón social es obligatoria")
        company.razon_social = data.razon_social

    if data.rut is not None:
        if not is_valid_rut(data.rut):
            raise ValidationError("RUT inválido")
        company.rut = data.rut

    if data.nombre_comercial is not None:
        company.nombre_comercial = data.nombre_comercial

    if data.activo is not None:
        company.activo = data.activo

    valor_nuevo = {
        "razon_social": company.razon_social,
        "rut": company.rut,
        "nombre_comercial": company.nombre_comercial,
        "activo": company.activo,
    }

    session.add(
        AuditLog(
            id=uuid.uuid4(),
            company_id=actor.company_id,
            usuario_id=actor.user_id,
            accion="company.update",
            modulo="core.company",
            entidad="company",
            entidad_id=company.id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )
    await session.commit()
    return company
