"""
Tests de concurrencia REAL contra PostgreSQL (06_MODULE_02_SPEC.md §L,
obligatorio, no opcional): apertura simultánea de la misma mesa, correlativo
diario bajo N creaciones simultáneas, y cancelación simultánea del mismo
order_item (la única transición de ítem que existe en este incremento).

Estos tests NO usan el fixture `db_session`/`client` del resto de la suite:
ese fixture comparte una única `AsyncSession` (y por lo tanto una única
conexión) envuelta en una transacción con SAVEPOINT que se revierte al
finalizar — perfecto para aislar tests entre sí, pero inútil para probar
condiciones de carrera reales, porque dos tareas concurrentes sobre la MISMA
sesión no se ejecutan en paralelo a nivel de conexión (SQLAlchemy no permite
uso concurrente de una sesión) y nunca verían el bloqueo/serialización real
que Postgres aplica entre conexiones distintas.

En su lugar, cada tarea concurrente abre su propia `AsyncSession` (por lo
tanto su propia conexión física) contra `gastroerp_test`, hace commits
reales, y el fixture `real_seed` limpia manualmente lo creado al finalizar
(no hay SAVEPOINT que revertir: los datos de setup y las operaciones
concurrentes se comprometen de verdad, que es precisamente lo que se
necesita para ejercitar el `UPDATE ... WHERE estado = 'libre'` y el
`INSERT ... ON CONFLICT DO UPDATE` bajo carga concurrente real).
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
from gastroerp.application.orders import use_cases
from gastroerp.application.orders.dto import CancelOrderItemInput, CreateOrderInput, CreateOrderItemInput
from gastroerp.core.config import get_settings
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.categories.models import Category
from gastroerp.domain.companies.models import Company
from gastroerp.domain.errors import ConflictError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.products.models import Product
from gastroerp.domain.roles.models import Role
from gastroerp.domain.tables.models import Table
from gastroerp.domain.users.models import User, UserLocation
from gastroerp.infrastructure.db.seed import seed_cancellation_reasons, seed_company_roles_and_permissions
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
            razon_social="Concurrencia Test",
            rut=make_valid_rut(),
            plan="lite",
            activo=True,
        )
        session.add(company)
        await session.flush()

        location = Location(id=uuid.uuid4(), company_id=company.id, nombre="Local Concurrencia")
        session.add(location)
        await session.flush()

        table = Table(
            id=uuid.uuid4(), location_id=location.id, numero=1, capacidad=4, estado="libre", activo=True
        )
        session.add(table)

        category = Category(id=uuid.uuid4(), company_id=company.id, nombre="Categoría Concurrencia")
        session.add(category)
        await session.flush()

        product = Product(
            id=uuid.uuid4(),
            company_id=company.id,
            category_id=category.id,
            kitchen_station_id=None,
            nombre="Producto Concurrencia",
            sku=f"SKU-{uuid.uuid4().hex[:8]}",
            precio_venta=Decimal("1000"),
            tiene_receta=False,
            requiere_preparacion=False,
            activo=True,
            disponible=True,
        )
        session.add(product)

        await seed_cancellation_reasons(session)
        await seed_company_roles_and_permissions(session, company.id)
        role = (
            await session.execute(
                select(Role).where(Role.company_id == company.id, Role.code == "GARZON")
            )
        ).scalar_one()

        user = User(
            id=uuid.uuid4(),
            company_id=company.id,
            role_id=role.id,
            email=f"{uuid.uuid4().hex[:10]}@test.com",
            password_hash=hash_password("clave-segura-123"),
            nombre="Garzón Concurrencia",
            activo=True,
        )
        session.add(user)
        await session.flush()
        session.add(UserLocation(id=uuid.uuid4(), user_id=user.id, location_id=location.id))

        reason = (
            await session.execute(select(CancellationReason).where(CancellationReason.codigo == "otro"))
        ).scalar_one()

        await session.commit()

    yield engine, session_factory, company.id, location.id, table.id, product.id, user.id, reason.id

    async with session_factory() as session:
        await session.execute(
            text(
                "DELETE FROM order_item_modifiers WHERE order_item_id IN "
                "(SELECT id FROM order_items WHERE order_id IN "
                "(SELECT id FROM orders WHERE company_id = :cid))"
            ),
            {"cid": company.id},
        )
        await session.execute(
            text(
                "DELETE FROM order_items WHERE order_id IN "
                "(SELECT id FROM orders WHERE company_id = :cid)"
            ),
            {"cid": company.id},
        )
        await session.execute(text("DELETE FROM orders WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(
            text("DELETE FROM order_daily_counters WHERE location_id = :lid"), {"lid": location.id}
        )
        await session.execute(text("DELETE FROM products WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(text("DELETE FROM categories WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(text("DELETE FROM audit_logs WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(text("DELETE FROM user_locations WHERE user_id = :uid"), {"uid": user.id})
        await session.execute(text("DELETE FROM users WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(
            text(
                "DELETE FROM role_permissions WHERE role_id IN "
                "(SELECT id FROM roles WHERE company_id = :cid)"
            ),
            {"cid": company.id},
        )
        await session.execute(text("DELETE FROM roles WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(text("DELETE FROM tables WHERE location_id = :lid"), {"lid": location.id})
        await session.execute(text("DELETE FROM locations WHERE id = :lid"), {"lid": location.id})
        await session.execute(text("DELETE FROM companies WHERE id = :cid"), {"cid": company.id})
        await session.commit()

    await engine.dispose()


@pytest.mark.asyncio
async def test_apertura_simultanea_de_la_misma_mesa_un_exito_un_conflicto(real_seed) -> None:
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id = real_seed

    async def _attempt() -> tuple[str, uuid.UUID | None]:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            try:
                order = await use_cases.create_order(
                    session,
                    actor,
                    CreateOrderInput(
                        client_request_id=uuid.uuid4(),
                        location_id=location_id,
                        tipo="mesa",
                        table_id=table_id,
                    ),
                )
                return "ok", order.id
            except ConflictError:
                return "conflict", None

    results = await asyncio.gather(_attempt(), _attempt())
    outcomes = [r[0] for r in results]
    assert outcomes.count("ok") == 1
    assert outcomes.count("conflict") == 1

    async with session_factory() as session:
        table = await session.get(Table, table_id)
        assert table is not None
        assert table.estado == "ocupada"


@pytest.mark.asyncio
async def test_correlativo_diario_bajo_concurrencia_real_es_unico_y_sin_huecos(real_seed) -> None:
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id = real_seed
    n = 10

    async def _attempt() -> int:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            order = await use_cases.create_order(
                session,
                actor,
                CreateOrderInput(
                    client_request_id=uuid.uuid4(), location_id=location_id, tipo="mostrador"
                ),
            )
            return order.numero_diario

    results = await asyncio.gather(*[_attempt() for _ in range(n)])

    assert len(set(results)) == n, f"números duplicados: {results}"
    assert sorted(results) == list(range(1, n + 1)), f"huecos en la secuencia: {sorted(results)}"


@pytest.mark.asyncio
async def test_cancelacion_simultanea_del_mismo_item_un_exito_un_conflicto(real_seed) -> None:
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id = real_seed

    async with session_factory() as session:
        actor = await load_auth_context(session, user_id)
        order = await use_cases.create_order(
            session,
            actor,
            CreateOrderInput(
                client_request_id=uuid.uuid4(),
                location_id=location_id,
                tipo="mostrador",
                items=(
                    CreateOrderItemInput(
                        client_request_id=uuid.uuid4(), product_id=product_id, cantidad=Decimal("1")
                    ),
                ),
            ),
        )
        detail = await use_cases.get_order_detail(session, actor, order.id)
        item_id = detail.items[0].id
        order_id = order.id

    async def _attempt() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            try:
                await use_cases.cancel_item(
                    session,
                    actor,
                    order_id,
                    item_id,
                    CancelOrderItemInput(cancellation_reason_id=reason_id),
                )
                return "ok"
            except ConflictError:
                return "conflict"

    results = await asyncio.gather(_attempt(), _attempt())
    assert results.count("ok") == 1
    assert results.count("conflict") == 1
