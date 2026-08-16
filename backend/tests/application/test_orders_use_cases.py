"""
Tests de aplicación de órdenes (06_MODULE_02_SPEC.md §L "Aplicación": caso
feliz + violaciones de cada regla de §F). Llaman directamente a las
funciones de `application/orders/use_cases.py`, sin pasar por HTTP —
distinto de `tests/api/test_orders.py`, que valida el contrato HTTP
completo.

Verificación pedida por la spec v1.2 §L: se confirmó que `tests/application/`
NUNCA existió en el Módulo 01 — antes de este módulo, el directorio solo
tenía `__init__.py`, sin un solo archivo de test (verificado leyendo el
repo, no de memoria). No es que `02_ARCHITECTURE.md` haya quedado
desactualizado respecto a una práctica real de usar mocks; es que esta capa
de test específica nunca se construyó hasta el Incremento 1 de este módulo.
La convención real y consistente de todo el proyecto, en las tres capas que
sí existían (`tests/api/`, `tests/domain/`), siempre fue PostgreSQL real —
`02_ARCHITECTURE.md §4` ("tests de integración... no mock") es la que sí
tiene precedente real. Se sigue esa convención acá también: DB real, pero
llamando los casos de uso directamente en vez de vía HTTP, que es lo que
distingue esta capa de `tests/api/`.
"""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import load_auth_context
from gastroerp.application.orders import use_cases
from gastroerp.application.orders.dto import (
    CancelOrderInput,
    CancelOrderItemInput,
    CreateOrderInput,
    CreateOrderItemInput,
)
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
    from gastroerp.domain.products.models import ProductModifier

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
    db_session.add(
        ProductModifier(
            id=uuid.uuid4(), product_id=product.id, product_variant_id=None, modifier_group_id=group.id
        )
    )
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
async def test_modificador_no_asociado_al_producto_es_rechazado(db_session: AsyncSession) -> None:
    """06_MODULE_02_SPEC.md §F, corrección post-Incremento 1: un modificador
    que existe y es de la misma empresa pero no está asociado a ESTE
    producto vía product_modifiers debe rechazarse."""
    from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("1000"))
    group = ModifierGroup(
        id=uuid.uuid4(),
        company_id=company.id,
        nombre="Punto de cocción",
        tipo_seleccion="unica",
        obligatorio=True,
        min_selecciones=1,
        max_selecciones=1,
    )
    db_session.add(group)
    await db_session.flush()
    modifier = Modifier(
        id=uuid.uuid4(), modifier_group_id=group.id, nombre="Término medio", precio_adicional=Decimal("0")
    )
    db_session.add(modifier)
    await db_session.flush()
    # Deliberadamente NO se crea ProductModifier: el grupo nunca se asoció a este producto.

    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ValidationError):
        await use_cases.create_order(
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
                        cantidad=Decimal("1"),
                        modifier_ids=(modifier.id,),
                    ),
                ),
            ),
        )


@pytest.mark.asyncio
async def test_precio_de_modificador_queda_fijo_aunque_el_catalogo_cambie_despues(
    db_session: AsyncSession,
) -> None:
    """06_MODULE_02_SPEC.md §D: order_item_modifiers.precio_adicional es un
    snapshot copiado al agregar el modificador, nunca recalculado."""
    from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup
    from gastroerp.domain.products.models import ProductModifier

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
        id=uuid.uuid4(), modifier_group_id=group.id, nombre="Extra queso", precio_adicional=Decimal("500")
    )
    db_session.add(modifier)
    db_session.add(
        ProductModifier(
            id=uuid.uuid4(), product_id=product.id, product_variant_id=None, modifier_group_id=group.id
        )
    )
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
                    cantidad=Decimal("1"),
                    modifier_ids=(modifier.id,),
                ),
            ),
        ),
    )
    assert order.total == Decimal("1500")

    # El precio del catálogo sube DESPUÉS de agregar el ítem.
    modifier.precio_adicional = Decimal("900")
    await db_session.flush()

    # Agregar un ítem nuevo dispara un recálculo de total — el ítem ya
    # existente no debe verse afectado por el nuevo precio del catálogo.
    await use_cases.add_item(
        db_session,
        actor,
        order.id,
        CreateOrderItemInput(client_request_id=uuid.uuid4(), product_id=product.id, cantidad=Decimal("1")),
    )
    await db_session.refresh(order)
    # ítem 1: 1000 + 500 (snapshot histórico, no 900) + ítem 2: 1000 = 2500
    assert order.total == Decimal("2500")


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


# --------------------------------------------------------------------------
# Incremento 2: transiciones de cocina/entrega, estado_servicio automático,
# cancelación escalonada (06_MODULE_02_SPEC.md §E, §F, §O).
# --------------------------------------------------------------------------


async def _company_with_order_and_item(
    session: AsyncSession, *, cantidad: Decimal = Decimal("1"), precio_venta: Decimal = Decimal("1000")
):
    company = await make_company(session)
    location = await make_location(session, company)
    category = await make_category(session, company)
    product = await make_product(session, company, category, precio_venta=precio_venta)
    roles = await seed_company(session, company)
    admin, _ = await make_user(session, company, roles["ADMIN"], [location])
    admin_actor = await load_auth_context(session, admin.id)

    order = await use_cases.create_order(
        session,
        admin_actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(),
            location_id=location.id,
            tipo="mostrador",
            items=(
                CreateOrderItemInput(
                    client_request_id=uuid.uuid4(), product_id=product.id, cantidad=cantidad
                ),
            ),
        ),
    )
    detail = await use_cases.get_order_detail(session, admin_actor, order.id)
    item = detail.items[0]
    return company, location, roles, admin_actor, order, item


@pytest.mark.asyncio
async def test_send_to_kitchen_transiciona_item_y_abre_en_preparacion_la_orden(
    db_session: AsyncSession,
) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)

    updated = await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)

    assert updated.estado == "recibido"
    assert updated.enviado_a_cocina_en is not None
    await db_session.refresh(order)
    assert order.estado_servicio == "en_preparacion"


@pytest.mark.asyncio
async def test_send_to_kitchen_item_ya_recibido_da_conflicto(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)

    with pytest.raises(ConflictError):
        await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)


@pytest.mark.asyncio
async def test_update_kitchen_status_avanza_recibido_a_en_preparacion_a_listo(
    db_session: AsyncSession,
) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)

    en_preparacion = await use_cases.update_kitchen_status(
        db_session, actor, order.id, item.id, "en_preparacion"
    )
    assert en_preparacion.estado == "en_preparacion"
    assert en_preparacion.en_preparacion_en is not None

    listo = await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "listo")
    assert listo.estado == "listo"
    assert listo.listo_en is not None


@pytest.mark.asyncio
async def test_update_kitchen_status_salto_no_adyacente_da_conflicto(db_session: AsyncSession) -> None:
    """nuevo -> listo directo, sin pasar por recibido/en_preparacion (§J)."""
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)

    with pytest.raises(ConflictError):
        await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "listo")


@pytest.mark.asyncio
async def test_update_kitchen_status_valor_invalido_es_rechazado(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)

    with pytest.raises(ValidationError):
        await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "entregado")


@pytest.mark.asyncio
async def test_deliver_item_listo_a_entregado_marca_orden_servida(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "en_preparacion")
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "listo")

    delivered = await use_cases.deliver_item(db_session, actor, order.id, item.id)

    assert delivered.estado == "entregado"
    assert delivered.entregado_en is not None
    await db_session.refresh(order)
    assert order.estado_servicio == "servida"


@pytest.mark.asyncio
async def test_deliver_item_no_listo_da_conflicto(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)

    with pytest.raises(ConflictError):
        await use_cases.deliver_item(db_session, actor, order.id, item.id)


@pytest.mark.asyncio
async def test_orden_no_pasa_a_servida_si_queda_un_item_pendiente(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item_1 = await _company_with_order_and_item(db_session)

    category = await make_category(db_session, company, nombre="Categoría 2")
    from gastroerp.domain.products.models import Product as _Product

    product_2 = _Product(
        id=uuid.uuid4(),
        company_id=company.id,
        category_id=category.id,
        kitchen_station_id=None,
        nombre="Producto 2",
        sku=f"SKU-{uuid.uuid4().hex[:8]}",
        precio_venta=Decimal("500"),
        tiene_receta=False,
        requiere_preparacion=False,
        activo=True,
        disponible=True,
    )
    db_session.add(product_2)
    await db_session.flush()

    item_2 = await use_cases.add_item(
        db_session,
        actor,
        order.id,
        CreateOrderItemInput(client_request_id=uuid.uuid4(), product_id=product_2.id, cantidad=Decimal("1")),
    )

    # Solo el primer ítem se entrega — el segundo queda 'nuevo'.
    await use_cases.send_to_kitchen(db_session, actor, order.id, item_1.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item_1.id, "en_preparacion")
    await use_cases.update_kitchen_status(db_session, actor, order.id, item_1.id, "listo")
    await use_cases.deliver_item(db_session, actor, order.id, item_1.id)

    await db_session.refresh(order)
    assert order.estado_servicio == "en_preparacion"
    assert item_2.estado == "nuevo"


@pytest.mark.asyncio
async def test_agregar_item_a_orden_servida_la_vuelve_a_en_preparacion(db_session: AsyncSession) -> None:
    """06_MODULE_02_SPEC.md §E (v1.4, decisión del Product Owner post-
    Incremento 3): agregar un ítem a una orden SERVIDA está permitido y la
    hace volver a EN_PREPARACION automáticamente — servida no es un estado
    final feliz que solo se abandona por anulación."""
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "en_preparacion")
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "listo")
    await use_cases.deliver_item(db_session, actor, order.id, item.id)

    await db_session.refresh(order)
    assert order.estado_servicio == "servida"

    category = await make_category(db_session, company, nombre="Postres")
    product_postre = await make_product(db_session, company, category, precio_venta=Decimal("800"))

    new_item = await use_cases.add_item(
        db_session,
        actor,
        order.id,
        CreateOrderItemInput(
            client_request_id=uuid.uuid4(), product_id=product_postre.id, cantidad=Decimal("1")
        ),
    )

    await db_session.refresh(order)
    assert order.estado_servicio == "en_preparacion"
    assert new_item.estado == "nuevo"


@pytest.mark.asyncio
async def test_cancelar_el_ultimo_item_pendiente_dispara_servida(db_session: AsyncSession) -> None:
    """06_MODULE_02_SPEC.md §K (v1.3): 'orden con dos ítems, uno ya
    ENTREGADO y otro NUEVO; se cancela el NUEVO (el único no entregado que
    quedaba); orders.estado_servicio pasa automáticamente a SERVIDA' — el
    gap real reportado tras el Incremento 2: cancel_item no disparaba este
    recálculo."""
    company, location, roles, actor, order, item_1 = await _company_with_order_and_item(db_session)

    category = await make_category(db_session, company, nombre="Categoría 2")
    from gastroerp.domain.products.models import Product as _Product

    product_2 = _Product(
        id=uuid.uuid4(),
        company_id=company.id,
        category_id=category.id,
        kitchen_station_id=None,
        nombre="Producto 2",
        sku=f"SKU-{uuid.uuid4().hex[:8]}",
        precio_venta=Decimal("500"),
        tiene_receta=False,
        requiere_preparacion=False,
        activo=True,
        disponible=True,
    )
    db_session.add(product_2)
    await db_session.flush()
    item_2 = await use_cases.add_item(
        db_session,
        actor,
        order.id,
        CreateOrderItemInput(client_request_id=uuid.uuid4(), product_id=product_2.id, cantidad=Decimal("1")),
    )

    # item_1 llega hasta ENTREGADO; item_2 queda 'nuevo'.
    await use_cases.send_to_kitchen(db_session, actor, order.id, item_1.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item_1.id, "en_preparacion")
    await use_cases.update_kitchen_status(db_session, actor, order.id, item_1.id, "listo")
    await use_cases.deliver_item(db_session, actor, order.id, item_1.id)
    await db_session.refresh(order)
    assert order.estado_servicio == "en_preparacion"  # todavía no, item_2 sigue pendiente

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await use_cases.cancel_item(
        db_session, actor, order.id, item_2.id, CancelOrderItemInput(cancellation_reason_id=reason.id)
    )

    await db_session.refresh(order)
    assert order.estado_servicio == "servida"


@pytest.mark.asyncio
async def test_cancelar_el_unico_item_de_una_orden_no_la_deja_en_servida(db_session: AsyncSession) -> None:
    """06_MODULE_02_SPEC.md §K (v1.3): un solo ítem, cualquier estado no
    terminal; se cancela (la orden queda sin ningún ítem entregado);
    orders.estado_servicio NO pasa a SERVIDA — nada se sirvió."""
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)
    await db_session.refresh(order)
    assert order.estado_servicio == "en_preparacion"

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await use_cases.cancel_item(
        db_session, actor, order.id, item.id, CancelOrderItemInput(cancellation_reason_id=reason.id)
    )

    await db_session.refresh(order)
    assert order.estado_servicio == "en_preparacion"
    assert order.estado_servicio != "servida"


@pytest.mark.asyncio
async def test_cancelar_item_en_preparacion_con_permiso_escalado_es_aceptado(
    db_session: AsyncSession,
) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "en_preparacion")
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])
    gerente_actor = await load_auth_context(db_session, gerente.id)

    cancelled = await use_cases.cancel_item(
        db_session,
        gerente_actor,
        order.id,
        item.id,
        CancelOrderItemInput(cancellation_reason_id=reason.id, cancelacion_detalle="Cliente se retiró"),
    )

    assert cancelled.estado == "cancelado"
    assert cancelled.cancellation_reason_id == reason.id


@pytest.mark.asyncio
async def test_cancelar_item_en_preparacion_sin_permiso_escalado_da_403(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "en_preparacion")
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])
    garzon_actor = await load_auth_context(db_session, garzon.id)

    with pytest.raises(ForbiddenError):
        await use_cases.cancel_item(
            db_session,
            garzon_actor,
            order.id,
            item.id,
            CancelOrderItemInput(cancellation_reason_id=reason.id),
        )


@pytest.mark.asyncio
async def test_cancelar_item_entregado_es_rechazado_incluso_para_admin(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "en_preparacion")
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "listo")
    await use_cases.deliver_item(db_session, actor, order.id, item.id)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    with pytest.raises(ConflictError):
        await use_cases.cancel_item(
            db_session,
            actor,  # ADMIN
            order.id,
            item.id,
            CancelOrderItemInput(cancellation_reason_id=reason.id),
        )


@pytest.mark.asyncio
async def test_cocina_no_tiene_permiso_para_cancelar_ningun_estado(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])
    cocina_actor = await load_auth_context(db_session, cocina.id)

    # Desde 'nuevo' (tramo simple) — COCINA tampoco tiene order_items.manage.
    with pytest.raises(ForbiddenError):
        await use_cases.cancel_item(
            db_session,
            cocina_actor,
            order.id,
            item.id,
            CancelOrderItemInput(cancellation_reason_id=reason.id),
        )


# --------------------------------------------------------------------------
# Incremento 3: anulación completa de orden (06_MODULE_02_SPEC.md §F.5, §G).
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancelar_orden_tipo_mesa_libera_la_mesa(db_session: AsyncSession) -> None:
    from gastroerp.domain.tables.models import Table

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    admin_actor = await load_auth_context(db_session, admin.id)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await use_cases.create_order(
        db_session,
        admin_actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(), location_id=location.id, tipo="mesa", table_id=table.id
        ),
    )
    await db_session.refresh(table)
    assert table.estado == "ocupada"

    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])
    gerente_actor = await load_auth_context(db_session, gerente.id)

    cancelled = await use_cases.cancel_order(
        db_session,
        gerente_actor,
        order.id,
        CancelOrderInput(cancellation_reason_id=reason.id, cancelacion_detalle="Cliente se retiró"),
    )

    assert cancelled.estado_servicio == "anulada"
    assert cancelled.cancellation_reason_id == reason.id
    assert cancelled.anulada_por == gerente.id
    assert cancelled.anulada_en is not None

    refreshed_table = await db_session.get(Table, table.id)
    assert refreshed_table is not None
    assert refreshed_table.estado == "libre"


@pytest.mark.asyncio
async def test_cancelar_orden_cancela_en_cascada_items_no_terminales(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item_1 = await _company_with_order_and_item(db_session)

    category = await make_category(db_session, company, nombre="Categoría 2")
    from gastroerp.domain.products.models import Product as _Product

    product_2 = _Product(
        id=uuid.uuid4(),
        company_id=company.id,
        category_id=category.id,
        kitchen_station_id=None,
        nombre="Producto 2",
        sku=f"SKU-{uuid.uuid4().hex[:8]}",
        precio_venta=Decimal("500"),
        tiene_receta=False,
        requiere_preparacion=False,
        activo=True,
        disponible=True,
    )
    db_session.add(product_2)
    await db_session.flush()
    item_2 = await use_cases.add_item(
        db_session,
        actor,
        order.id,
        CreateOrderItemInput(client_request_id=uuid.uuid4(), product_id=product_2.id, cantidad=Decimal("1")),
    )

    # item_1 avanza a en_preparacion; item_2 queda 'nuevo'.
    await use_cases.send_to_kitchen(db_session, actor, order.id, item_1.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item_1.id, "en_preparacion")

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await use_cases.cancel_order(
        db_session, actor, order.id, CancelOrderInput(cancellation_reason_id=reason.id)
    )

    detail = await use_cases.get_order_detail(db_session, actor, order.id)
    items_by_id = {i.id: i for i in detail.items}
    assert items_by_id[item_1.id].estado == "cancelado"
    assert items_by_id[item_1.id].cancellation_reason_id == reason.id
    assert items_by_id[item_2.id].estado == "cancelado"
    assert items_by_id[item_2.id].cancellation_reason_id == reason.id


@pytest.mark.asyncio
async def test_cancelar_orden_no_toca_items_ya_entregados(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await use_cases.send_to_kitchen(db_session, actor, order.id, item.id)
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "en_preparacion")
    await use_cases.update_kitchen_status(db_session, actor, order.id, item.id, "listo")
    await use_cases.deliver_item(db_session, actor, order.id, item.id)

    await db_session.refresh(order)
    assert order.estado_servicio == "servida"

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    cancelled_order = await use_cases.cancel_order(
        db_session, actor, order.id, CancelOrderInput(cancellation_reason_id=reason.id)
    )

    assert cancelled_order.estado_servicio == "anulada"
    detail = await use_cases.get_order_detail(db_session, actor, order.id)
    assert detail.items[0].estado == "entregado"
    assert detail.items[0].cancellation_reason_id is None


@pytest.mark.asyncio
async def test_cancelar_orden_recalcula_total_excluyendo_items_cancelados(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(
        db_session, precio_venta=Decimal("1000")
    )
    await db_session.refresh(order)
    assert order.total == Decimal("1000")

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    cancelled_order = await use_cases.cancel_order(
        db_session, actor, order.id, CancelOrderInput(cancellation_reason_id=reason.id)
    )

    assert cancelled_order.total == Decimal("0")


@pytest.mark.asyncio
async def test_cancelar_orden_ya_anulada_da_conflicto(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await use_cases.cancel_order(db_session, actor, order.id, CancelOrderInput(cancellation_reason_id=reason.id))

    with pytest.raises(ConflictError):
        await use_cases.cancel_order(
            db_session, actor, order.id, CancelOrderInput(cancellation_reason_id=reason.id)
        )


@pytest.mark.asyncio
async def test_agregar_item_a_orden_anulada_es_rechazado(db_session: AsyncSession) -> None:
    company, location, roles, actor, order, item = await _company_with_order_and_item(db_session)
    category = await make_category(db_session, company, nombre="Categoría 2")
    product_2 = await make_product(db_session, company, category, precio_venta=Decimal("500"))
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await use_cases.cancel_order(db_session, actor, order.id, CancelOrderInput(cancellation_reason_id=reason.id))

    with pytest.raises(ValidationError):
        await use_cases.add_item(
            db_session,
            actor,
            order.id,
            CreateOrderItemInput(
                client_request_id=uuid.uuid4(), product_id=product_2.id, cantidad=Decimal("1")
            ),
        )