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
from gastroerp.application.orders.dto import (
    CancelOrderInput,
    CancelOrderItemInput,
    CreateOrderInput,
    CreateOrderItemInput,
)
from gastroerp.core.config import get_settings
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.categories.models import Category
from gastroerp.domain.companies.models import Company
from gastroerp.domain.errors import ConflictError, ForbiddenError, ValidationError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.orders.models import Order, OrderItem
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
        roles_by_code = {
            r.code: r
            for r in (
                await session.execute(select(Role).where(Role.company_id == company.id))
            ).scalars().all()
        }

        user = User(
            id=uuid.uuid4(),
            company_id=company.id,
            role_id=roles_by_code["GARZON"].id,
            email=f"{uuid.uuid4().hex[:10]}@test.com",
            password_hash=hash_password("clave-segura-123"),
            nombre="Garzón Concurrencia",
            activo=True,
        )
        session.add(user)
        admin_user = User(
            id=uuid.uuid4(),
            company_id=company.id,
            role_id=roles_by_code["ADMIN"].id,
            email=f"{uuid.uuid4().hex[:10]}@test.com",
            password_hash=hash_password("clave-segura-123"),
            nombre="Admin Concurrencia",
            activo=True,
        )
        session.add(admin_user)
        await session.flush()
        session.add(UserLocation(id=uuid.uuid4(), user_id=user.id, location_id=location.id))
        session.add(UserLocation(id=uuid.uuid4(), user_id=admin_user.id, location_id=location.id))

        reason = (
            await session.execute(select(CancellationReason).where(CancellationReason.codigo == "otro"))
        ).scalar_one()

        await session.commit()

    yield (
        engine,
        session_factory,
        company.id,
        location.id,
        table.id,
        product.id,
        user.id,
        reason.id,
        admin_user.id,
    )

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
        await session.execute(text("DELETE FROM tables WHERE location_id = :lid"), {"lid": location.id})
        await session.execute(text("DELETE FROM locations WHERE id = :lid"), {"lid": location.id})
        await session.execute(text("DELETE FROM companies WHERE id = :cid"), {"cid": company.id})
        await session.commit()

    await engine.dispose()


@pytest.mark.asyncio
async def test_apertura_simultanea_de_la_misma_mesa_un_exito_un_conflicto(real_seed) -> None:
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id, admin_user_id = real_seed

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
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id, admin_user_id = real_seed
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
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id, admin_user_id = real_seed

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


@pytest.mark.asyncio
async def test_transicion_de_cocina_simultanea_del_mismo_item_un_exito_un_conflicto(real_seed) -> None:
    """§L: 'transición simultánea del mismo order_item desde dos requests' —
    en el Incremento 1 esto se cubrió con la cancelación (única transición
    que existía). Este incremento agrega una transición de cocina real:
    recibido -> en_preparacion, dos intentos concurrentes sobre el mismo
    ítem, exactamente uno debe ganar."""
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id, admin_user_id = (
        real_seed
    )

    async with session_factory() as session:
        actor = await load_auth_context(session, admin_user_id)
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
        await use_cases.send_to_kitchen(session, actor, order_id, item_id)

    async def _attempt() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, admin_user_id)
            try:
                await use_cases.update_kitchen_status(session, actor, order_id, item_id, "en_preparacion")
                return "ok"
            except ConflictError:
                return "conflict"

    results = await asyncio.gather(_attempt(), _attempt())
    assert results.count("ok") == 1
    assert results.count("conflict") == 1

    async with session_factory() as session:
        item = await session.get(OrderItem, item_id)
        assert item is not None
        assert item.estado == "en_preparacion"


@pytest.mark.asyncio
async def test_cancelacion_de_garzon_nunca_gana_una_carrera_contra_transicion_a_en_preparacion(
    real_seed,
) -> None:
    """
    Prueba de seguridad, no solo de atomicidad: un GARZÓN sin
    `order_items.cancel_in_progress` no debe poder cancelar un ítem que,
    exactamente en el instante de su request, transicionó a en_preparacion
    por otra vía. `cancel_item` lee `item.estado` para decidir qué permiso
    exigir (a diferencia de las demás transiciones de este módulo) — este
    test verifica que esa lectura no abre una vía para que GARZÓN cancele
    fuera de su tramo autorizado: o gana la carrera y cancela un ítem que
    en ESE momento seguía en `recibido` (tramo simple, válido), o pierde y
    el ítem queda `en_preparacion` sin haberse cancelado — nunca un tercer
    resultado donde el ítem termina cancelado habiendo estado ya
    en_preparacion.
    """
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id, admin_user_id = (
        real_seed
    )

    async with session_factory() as session:
        admin_actor = await load_auth_context(session, admin_user_id)
        order = await use_cases.create_order(
            session,
            admin_actor,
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
        detail = await use_cases.get_order_detail(session, admin_actor, order.id)
        item_id = detail.items[0].id
        order_id = order.id
        await use_cases.send_to_kitchen(session, admin_actor, order_id, item_id)
        # El ítem queda en 'recibido' — tramo simple, GARZÓN sí puede cancelarlo AHORA.

    async def _garzon_cancel() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, user_id)
            try:
                await use_cases.cancel_item(
                    session, actor, order_id, item_id, CancelOrderItemInput(cancellation_reason_id=reason_id)
                )
                return "cancel_ok"
            except ConflictError:
                return "cancel_conflict"
            except ForbiddenError:
                return "cancel_forbidden"

    async def _admin_advance() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, admin_user_id)
            try:
                await use_cases.update_kitchen_status(session, actor, order_id, item_id, "en_preparacion")
                return "kitchen_ok"
            except ConflictError:
                return "kitchen_conflict"

    results = await asyncio.gather(_garzon_cancel(), _admin_advance())

    async with session_factory() as session:
        item = await session.get(OrderItem, item_id)
        assert item is not None

    if "cancel_ok" in results:
        # GARZÓN ganó la carrera: canceló el ítem MIENTRAS todavía era
        # 'recibido' — válido, y la transición de cocina debe haber perdido.
        assert item.estado == "cancelado"
        assert "kitchen_conflict" in results
    else:
        # La transición de cocina ganó — el ítem es 'en_preparacion' y
        # GARZÓN nunca debe haber logrado cancelarlo.
        assert item.estado == "en_preparacion"
        assert "kitchen_ok" in results
        assert "cancel_ok" not in results


@pytest.mark.asyncio
async def test_anular_orden_compite_con_agregar_item_sin_dejar_estado_inconsistente(real_seed) -> None:
    """
    Incremento 3, caso de concurrencia pedido explícitamente: anular una
    orden mientras otro dispositivo intenta agregar un ítem simultáneamente.

    `add_item` toma `SELECT ... FOR UPDATE` sobre la orden antes de
    insertar (corrección de este incremento) y `cancel_order` hace su
    `UPDATE` sobre la misma fila — ambas quedan serializadas por el lock de
    fila de Postgres. Dos resultados finales son válidos, y se verifica que
    NUNCA ocurre un tercero (un ítem 'nuevo' vivo bajo una orden anulada):

    (a) `add_item` gana la carrera: el ítem se inserta ANTES de que la
        orden se anule; `cancel_order` la anula igual y cancela ese ítem en
        cascada (queda 'cancelado', no 'nuevo').
    (b) `cancel_order` gana la carrera: la orden queda anulada antes de que
        `add_item` intente insertar; `add_item` es rechazado (422/
        ValidationError), el ítem nunca llega a existir.
    """
    engine, session_factory, company_id, location_id, table_id, product_id, user_id, reason_id, admin_user_id = (
        real_seed
    )

    async with session_factory() as session:
        actor = await load_auth_context(session, admin_user_id)
        order = await use_cases.create_order(
            session,
            actor,
            CreateOrderInput(client_request_id=uuid.uuid4(), location_id=location_id, tipo="mostrador"),
        )
        order_id = order.id

    new_item_client_request_id = uuid.uuid4()

    async def _cancel_order() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, admin_user_id)
            try:
                await use_cases.cancel_order(
                    session, actor, order_id, CancelOrderInput(cancellation_reason_id=reason_id)
                )
                return "cancel_ok"
            except ConflictError:
                return "cancel_conflict"

    async def _add_item() -> str:
        async with session_factory() as session:
            actor = await load_auth_context(session, admin_user_id)
            try:
                await use_cases.add_item(
                    session,
                    actor,
                    order_id,
                    CreateOrderItemInput(
                        client_request_id=new_item_client_request_id,
                        product_id=product_id,
                        cantidad=Decimal("1"),
                    ),
                )
                return "add_ok"
            except ValidationError:
                return "add_rejected"

    results = await asyncio.gather(_cancel_order(), _add_item())

    async with session_factory() as session:
        order = await session.get(Order, order_id)
        assert order is not None
        assert order.estado_servicio == "anulada"

        items_stmt = select(OrderItem).where(OrderItem.order_id == order_id)
        items = list((await session.execute(items_stmt)).scalars().all())

    assert "cancel_ok" in results  # la orden siempre termina anulada en este escenario

    if "add_ok" in results:
        # (a): el ítem se insertó antes de la anulación -- debe haber sido
        # cancelado en cascada, nunca quedar 'nuevo'.
        assert len(items) == 1
        assert items[0].estado == "cancelado"
    else:
        # (b): add_item perdió la carrera -- el ítem nunca se creó.
        assert "add_rejected" in results
        assert len(items) == 0
