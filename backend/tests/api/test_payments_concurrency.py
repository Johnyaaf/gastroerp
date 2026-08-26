"""
Tests de concurrencia REAL contra PostgreSQL (08_MODULE_03_CAJA_SPEC.md §L,
obligatorio): cierre simultáneo de la misma orden desde dos dispositivos
(un éxito, un conflicto), y pago concurrente con anulación de orden en
paralelo (documenta el comportamiento real, no un supuesto "ganador único"
que el código actual no garantiza — ver el informe de entrega). Mismo
patrón que `tests/api/test_orders_concurrency.py`: cada tarea concurrente
abre su propia `AsyncSession` (su propia conexión física) contra
`gastroerp_test`, con commits reales.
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
from gastroerp.application.cash import payments as payment_use_cases
from gastroerp.application.cash import use_cases as cash_use_cases
from gastroerp.application.cash.dto import OpenCashSessionInput, RegisterPaymentInput
from gastroerp.application.orders import use_cases as order_use_cases
from gastroerp.application.orders.dto import CancelOrderInput, CreateOrderInput, CreateOrderItemInput
from gastroerp.core.config import get_settings
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.cash.models import CashRegister
from gastroerp.domain.categories.models import Category
from gastroerp.domain.companies.models import Company
from gastroerp.domain.errors import ConflictError, ValidationError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.orders.models import Order
from gastroerp.domain.payment_methods.models import PaymentMethod
from gastroerp.domain.products.models import Product
from gastroerp.domain.roles.models import Role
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
            razon_social="Pagos Concurrencia",
            rut=make_valid_rut(),
            plan="lite",
            activo=True,
        )
        session.add(company)
        await session.flush()

        location = Location(id=uuid.uuid4(), company_id=company.id, nombre="Local Concurrencia")
        session.add(location)
        await session.flush()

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
            precio_venta=Decimal("10000"),
            tiene_receta=False,
            requiere_preparacion=False,
            activo=True,
            disponible=True,
        )
        session.add(product)

        register = CashRegister(
            id=uuid.uuid4(), company_id=company.id, location_id=location.id, nombre="Caja 1", activo=True
        )
        session.add(register)

        payment_method = PaymentMethod(
            id=uuid.uuid4(), company_id=company.id, nombre="Efectivo", tipo="efectivo", activo=True
        )
        session.add(payment_method)

        await seed_cancellation_reasons(session)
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

        reason = (
            await session.execute(select(CancellationReason).where(CancellationReason.codigo == "otro"))
        ).scalar_one()

        await session.commit()

    yield (
        engine,
        session_factory,
        company.id,
        location.id,
        product.id,
        register.id,
        payment_method.id,
        user.id,
        reason.id,
    )

    async with session_factory() as session:
        await session.execute(
            text(
                "DELETE FROM payments WHERE order_id IN "
                "(SELECT id FROM orders WHERE company_id = :cid)"
            ),
            {"cid": company.id},
        )
        await session.execute(
            text(
                "DELETE FROM cash_movements WHERE cash_session_id IN "
                "(SELECT id FROM cash_sessions WHERE cash_register_id = :rid)"
            ),
            {"rid": register.id},
        )
        await session.execute(
            text("DELETE FROM cash_sessions WHERE cash_register_id = :rid"), {"rid": register.id}
        )
        await session.execute(text("DELETE FROM cash_registers WHERE id = :rid"), {"rid": register.id})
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
        await session.execute(
            text("DELETE FROM payment_methods WHERE company_id = :cid"), {"cid": company.id}
        )
        await session.execute(text("DELETE FROM products WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(text("DELETE FROM categories WHERE company_id = :cid"), {"cid": company.id})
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


async def _create_servida_order(session_factory, user_id, location_id, product_id) -> uuid.UUID:
    async with session_factory() as session:
        actor = await load_auth_context(session, user_id)
        order = await order_use_cases.create_order(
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
        detail = await order_use_cases.get_order_detail(session, actor, order.id)
        item_id = detail.items[0].id
        await order_use_cases.send_to_kitchen(session, actor, order.id, item_id)
        await order_use_cases.update_kitchen_status(session, actor, order.id, item_id, "en_preparacion")
        await order_use_cases.update_kitchen_status(session, actor, order.id, item_id, "listo")
        await order_use_cases.deliver_item(session, actor, order.id, item_id)
        return order.id


@pytest.mark.asyncio
async def test_cierre_simultaneo_de_la_misma_orden_un_exito_un_conflicto(real_seed) -> None:
    (
        engine,
        session_factory,
        company_id,
        location_id,
        product_id,
        register_id,
        payment_method_id,
        user_id,
        reason_id,
    ) = real_seed

    order_id = await _create_servida_order(session_factory, user_id, location_id, product_id)

    async with session_factory() as session:
        actor = await load_auth_context(session, user_id)
        cash_session = await cash_use_cases.open_cash_session(
            session, actor, OpenCashSessionInput(cash_register_id=register_id, fondo_inicial=Decimal("0"))
        )
        await payment_use_cases.register_payment(
            session,
            actor,
            order_id,
            RegisterPaymentInput(
                cash_session_id=cash_session.id,
                payment_method_id=payment_method_id,
                monto_recibido=Decimal("10000"),
            ),
        )

    async def _attempt() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            try:
                await payment_use_cases.close_order(session, actor, order_id)
                return "ok"
            except ConflictError:
                return "conflict"

    results = await asyncio.gather(_attempt(), _attempt())
    assert results.count("ok") == 1
    assert results.count("conflict") == 1

    async with session_factory() as session:
        order = await session.get(Order, order_id)
        assert order is not None
        assert order.estado_servicio == "cerrada"


@pytest.mark.asyncio
async def test_pago_concurrente_con_anulacion_de_orden_no_deja_estado_corrupto(real_seed) -> None:
    """
    Caso NO completamente resuelto por este incremento (documentado en el
    informe de entrega, no una garantía que el código dé hoy): `cancel_order`
    (Módulo 02) no chequea si la orden ya tiene pagos registrados, así que
    puede ganar su propia carrera igual que si no hubiera pago — la orden
    puede terminar `anulada` con un pago real registrado contra ella. Lo que
    SÍ está protegido acá (y es lo que este test verifica de verdad): la
    condición de `register_payment` sobre `estado_servicio == 'servida'` se
    evalúa bajo el mismo lock de fila que usa `cancel_order`, así que nunca
    hay una excepción cruda ni un estado a medio camino — el pago o se
    registra limpio (vio la orden todavía servida) o se rechaza limpio con
    ValidationError (vio la orden ya anulada).
    """
    (
        engine,
        session_factory,
        company_id,
        location_id,
        product_id,
        register_id,
        payment_method_id,
        user_id,
        reason_id,
    ) = real_seed

    order_id = await _create_servida_order(session_factory, user_id, location_id, product_id)

    async with session_factory() as session:
        actor = await load_auth_context(session, user_id)
        cash_session = await cash_use_cases.open_cash_session(
            session, actor, OpenCashSessionInput(cash_register_id=register_id, fondo_inicial=Decimal("0"))
        )
        cash_session_id = cash_session.id

    async def _pay() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            try:
                await payment_use_cases.register_payment(
                    session,
                    actor,
                    order_id,
                    RegisterPaymentInput(
                        cash_session_id=cash_session_id,
                        payment_method_id=payment_method_id,
                        monto_recibido=Decimal("10000"),
                    ),
                )
                return "ok"
            except ValidationError:
                return "rejected"

    async def _cancel() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            await order_use_cases.cancel_order(
                session, actor, order_id, CancelOrderInput(cancellation_reason_id=reason_id)
            )
            return "ok"

    pay_result, cancel_result = await asyncio.gather(_pay(), _cancel())

    assert pay_result in ("ok", "rejected")
    assert cancel_result == "ok"

    async with session_factory() as session:
        order = await session.get(Order, order_id)
        assert order is not None
        assert order.estado_servicio == "anulada"
