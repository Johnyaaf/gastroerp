"""
Tests de aplicación de órdenes (06_MODULE_02_SPEC.md §L "Aplicación": caso
feliz + violaciones de cada regla de §F). Llaman directamente a las
funciones de `application/orders/use_cases.py`, sin pasar por HTTP —
distinto de `tests/api/test_orders.py`, que valida el contrato HTTP
completo.

Nota de desviación disclosed: la spec pide "infraestructura mockeada" para
esta capa. Este proyecto nunca introdujo un patrón de mocks — todos los
incrementos anteriores testean contra PostgreSQL real (02_ARCHITECTURE.md
§4, "tests de integración... no mock", decisión ya cerrada). Se sigue esa
convención cerrada aquí también: DB real, pero llamando los casos de uso
directamente en vez de vía HTTP, que es lo que distingue esta capa de
`tests/api/`.
"""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import load_auth_context
from gastroerp.application.orders import use_cases
from gastroerp.application.orders.dto import CancelOrderItemInput, CreateOrderInput, CreateOrderItemInput
from gastroerp.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from tests.conftest import (
    get_cancellation_reason,
    make_category,
    make_company,
    make_location,
    make_product,
    make_table,
    make_user,
    seed_company,
    seed_global_catalogs,
)


async def _admin_context(session: AsyncSession, company, location):
    roles = await seed_company(session, company)
    admin, _ = await make_user(session, company, roles["ADMIN"], [location])
    return await load_auth_context(session, admin.id)


@pytest.mark.asyncio
async def test_crear_orden_tipo_mesa_abre_mesa_y_asigna_correlativo(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    actor = await _admin_context(db_session, company, location)

    order = await use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(), location_id=location.id, tipo="mesa", table_id=table.id
        ),
    )

    assert order.estado_servicio == "abierta"
    assert order.numero_diario == 1
    assert order.total == Decimal("0")

    await db_session.refresh(table)
    assert table.estado == "ocupada"


@pytest.mark.asyncio
async def test_crear_orden_sobre_mesa_ocupada_da_conflicto(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location, estado="ocupada")
    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ConflictError):
        await use_cases.create_order(
            db_session,
            actor,
            CreateOrderInput(
                client_request_id=uuid.uuid4(), location_id=location.id, tipo="mesa", table_id=table.id
            ),
        )


@pytest.mark.asyncio
async def test_crear_orden_mesa_sin_table_id_es_rechazada(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ValidationError):
        await use_cases.create_order(
            db_session,
            actor,
            CreateOrderInput(client_request_id=uuid.uuid4(), location_id=location.id, tipo="mesa"),
        )


@pytest.mark.asyncio
async def test_crear_orden_mostrador_con_table_id_es_rechazada(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ValidationError):
        await use_cases.create_order(
            db_session,
            actor,
            CreateOrderInput(
                client_request_id=uuid.uuid4(),
                location_id=location.id,
                tipo="mostrador",
                table_id=table.id,
            ),
        )


@pytest.mark.asyncio
async def test_reintento_con_mismo_client_request_id_no_duplica_orden(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    actor = await _admin_context(db_session, company, location)
    client_request_id = uuid.uuid4()

    order_1 = await use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=client_request_id, location_id=location.id, tipo="mesa", table_id=table.id
        ),
    )
    order_2 = await use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=client_request_id, location_id=location.id, tipo="mesa", table_id=table.id
        ),
    )

    assert order_1.id == order_2.id
    await db_session.refresh(table)
    assert table.estado == "ocupada"


@pytest.mark.asyncio
async def test_crear_orden_con_items_calcula_total_incluyendo_modificadores(
    db_session: AsyncSession,
) -> None:
    from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("1000"))
    group = ModifierGroup(
        id=uuid.uuid4(),
        company_id=company.id,
        nombre="Extras",
        tipo_seleccion="multiple",
        obligatorio=False,
        min_selecciones=0,
        max_selecciones=3,
    )
    db_session.add(group)
    await db_session.flush()
    modifier = Modifier(
        id=uuid.uuid4(),
        modifier_group_id=group.id,
        nombre="Extra queso",
        precio_adicional=Decimal("500"),
    )
    db_session.add(modifier)
    await db_session.flush()

    actor = await _admin_context(db_session, company, location)

    order = await use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(),
            location_id=location.id,
            tipo="mostrador",
            items=(
                CreateOrderItemInput(
                    client_request_id=uuid.uuid4(),
                    product_id=product.id,
                    cantidad=Decimal("2"),
                    modifier_ids=(modifier.id,),
                ),
            ),
        ),
    )

    # 2 * (1000 + 500) = 3000
    assert order.total == Decimal("3000")


@pytest.mark.asyncio
async def test_agregar_item_recalcula_total(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("1500"))
    actor = await _admin_context(db_session, company, location)

    order = await use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(client_request_id=uuid.uuid4(), location_id=location.id, tipo="mostrador"),
    )
    await use_cases.add_item(
        db_session,
        actor,
        order.id,
        CreateOrderItemInput(client_request_id=uuid.uuid4(), product_id=product.id, cantidad=Decimal("1")),
    )

    await db_session.refresh(order)
    assert order.total == Decimal("1500")


@pytest.mark.asyncio
async def test_cancelar_item_nuevo_libera_su_monto_del_total(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("1000"))
    actor = await _admin_context(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(),
            location_id=location.id,
            tipo="mostrador",
            items=(
                CreateOrderItemInput(
                    client_request_id=uuid.uuid4(), product_id=product.id, cantidad=Decimal("1")
                ),
            ),
        ),
    )
    detail = await use_cases.get_order_detail(db_session, actor, order.id)
    item = detail.items[0]

    cancelled = await use_cases.cancel_item(
        db_session,
        actor,
        order.id,
        item.id,
        CancelOrderItemInput(cancellation_reason_id=reason.id, cancelacion_detalle=None),
    )

    assert cancelled.estado == "cancelado"
    assert cancelled.cancellation_reason_id == reason.id
    await db_session.refresh(order)
    assert order.total == Decimal("0")


@pytest.mark.asyncio
async def test_cancelar_item_ya_cancelado_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    actor = await _admin_context(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(),
            location_id=location.id,
            tipo="mostrador",
            items=(
                CreateOrderItemInput(
                    client_request_id=uuid.uuid4(), product_id=product.id, cantidad=Decimal("1")
                ),
            ),
        ),
    )
    detail = await use_cases.get_order_detail(db_session, actor, order.id)
    item = detail.items[0]

    await use_cases.cancel_item(
        db_session,
        actor,
        order.id,
        item.id,
        CancelOrderItemInput(cancellation_reason_id=reason.id),
    )

    with pytest.raises(ConflictError):
        await use_cases.cancel_item(
            db_session,
            actor,
            order.id,
            item.id,
            CancelOrderItemInput(cancellation_reason_id=reason.id),
        )


@pytest.mark.asyncio
async def test_agregar_item_a_orden_de_otra_empresa_da_404(db_session: AsyncSession) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    category_a = await make_category(db_session, company_a)
    product_a = await make_product(db_session, company_a, category_a)
    actor_a = await _admin_context(db_session, company_a, location_a)

    order = await use_cases.create_order(
        db_session,
        actor_a,
        CreateOrderInput(client_request_id=uuid.uuid4(), location_id=location_a.id, tipo="mostrador"),
    )

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    actor_b = await _admin_context(db_session, company_b, location_b)

    with pytest.raises(NotFoundError):
        await use_cases.add_item(
            db_session,
            actor_b,
            order.id,
            CreateOrderItemInput(
                client_request_id=uuid.uuid4(), product_id=product_a.id, cantidad=Decimal("1")
            ),
        )


@pytest.mark.asyncio
async def test_crear_orden_en_local_fuera_del_alcance_del_usuario_da_403(
    db_session: AsyncSession,
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location_autorizado])
    actor = await load_auth_context(db_session, garzon.id)

    with pytest.raises(ForbiddenError):
        await use_cases.create_order(
            db_session,
            actor,
            CreateOrderInput(
                client_request_id=uuid.uuid4(), location_id=location_ajeno.id, tipo="mostrador"
            ),
        )
