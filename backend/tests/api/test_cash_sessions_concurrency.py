"""
Tests de concurrencia REAL contra PostgreSQL (08_MODULE_03_CAJA_SPEC.md §L,
obligatorio, no opcional): apertura simultánea de turno en la misma
`cash_register`. Mismo patrón que `tests/api/test_orders_concurrency.py` —
cada tarea concurrente abre su propia `AsyncSession` (su propia conexión
física) contra `gastroerp_test`, con commits reales; el fixture `real_seed`
limpia manualmente lo creado al finalizar.
"""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from gastroerp.application.auth.context import load_auth_context
from gastroerp.application.cash import use_cases
from gastroerp.application.cash.dto import OpenCashSessionInput
from gastroerp.core.config import get_settings
from gastroerp.domain.cash.models import CashRegister, CashSession
from gastroerp.domain.companies.models import Company
from gastroerp.domain.errors import ConflictError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.roles.models import Role
from gastroerp.domain.users.models import User, UserLocation
from gastroerp.infrastructure.db.seed import seed_company_roles_and_permissions
from gastroerp.infrastructure.security.password import hash_password
from tests.conftest import _test_database_url, make_valid_rut


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest_asyncio.fixture
async def real_seed() -> AsyncGenerator[tuple, None]:
    url = _test_database_url(get_settings().database_url)
    engine = create_async_engine(url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    async with session_factory() as session:
        company = Company(
            id=uuid.uuid4(),
            razon_social="Caja Concurrencia",
            rut=make_valid_rut(),
            plan="lite",
            activo=True,
        )
        session.add(company)
        await session.flush()

        location = Location(id=uuid.uuid4(), company_id=company.id, nombre="Local Concurrencia")
        session.add(location)
        await session.flush()

        register = CashRegister(
            id=uuid.uuid4(), company_id=company.id, location_id=location.id, nombre="Caja 1", activo=True
        )
        session.add(register)

        await seed_company_roles_and_permissions(session, company.id)
        role = (
            await session.execute(select(Role).where(Role.company_id == company.id, Role.code == "ADMIN"))
        ).scalar_one()

        user = User(
            id=uuid.uuid4(),
            company_id=company.id,
            role_id=role.id,
            email=f"{uuid.uuid4().hex[:10]}@test.com",
            password_hash=hash_password("clave-segura-123"),
            nombre="Admin Concurrencia",
            activo=True,
        )
        session.add(user)
        await session.flush()
        session.add(UserLocation(id=uuid.uuid4(), user_id=user.id, location_id=location.id))

        await session.commit()

    yield (engine, session_factory, company.id, location.id, register.id, user.id)

    async with session_factory() as session:
        await session.execute(
            text("DELETE FROM cash_movements WHERE cash_session_id IN "
                 "(SELECT id FROM cash_sessions WHERE cash_register_id = :rid)"),
            {"rid": register.id},
        )
        await session.execute(
            text("DELETE FROM cash_sessions WHERE cash_register_id = :rid"), {"rid": register.id}
        )
        await session.execute(text("DELETE FROM cash_registers WHERE id = :rid"), {"rid": register.id})
        await session.execute(text("DELETE FROM audit_logs WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(
            text(
                "DELETE FROM user_locations WHERE user_id IN "
                "(SELECT id FROM users WHERE company_id = :cid)"
            ),
            {"cid": company.id},
        )
        await session.execute(text("DELETE FROM users WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(
            text(
                "DELETE FROM role_permissions WHERE role_id IN "
                "(SELECT id FROM roles WHERE company_id = :cid)"
            ),
            {"cid": company.id},
        )
        await session.execute(text("DELETE FROM roles WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(text("DELETE FROM locations WHERE id = :lid"), {"lid": location.id})
        await session.execute(text("DELETE FROM companies WHERE id = :cid"), {"cid": company.id})
        await session.commit()

    await engine.dispose()


@pytest.mark.asyncio
async def test_apertura_simultanea_de_turno_en_la_misma_caja_un_exito_un_conflicto(real_seed) -> None:
    engine, session_factory, company_id, location_id, register_id, user_id = real_seed

    async def _attempt() -> tuple[str, uuid.UUID | None]:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            try:
                cash_session = await use_cases.open_cash_session(
                    session,
                    actor,
                    OpenCashSessionInput(cash_register_id=register_id, fondo_inicial=Decimal("0")),
                )
                return "ok", cash_session.id
            except ConflictError:
                return "conflict", None

    results = await asyncio.gather(_attempt(), _attempt())
    outcomes = [r[0] for r in results]
    assert outcomes.count("ok") == 1
    assert outcomes.count("conflict") == 1

    async with session_factory() as session:
        open_count = (
            await session.execute(
                select(CashSession).where(
                    CashSession.cash_register_id == register_id, CashSession.estado == "abierta"
                )
            )
        ).scalars().all()
        assert len(open_count) == 1
