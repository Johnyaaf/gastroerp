"""
Tests de contrato HTTP de CRUD de recipes/recipe_items (10_MODULE_04_SPEC.md
v1.2 §D, §E, §H, Incremento 2). Versionado: "editar" nunca muta una versión
existente, cierra la vigente y crea una nueva (mismo principio de precio
histórico fijo que `order_items.precio_unitario`).
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.orders.models import Order, OrderItem
from tests.conftest import (
    auth_header_for,
    make_category,
    make_company,
    make_ingredient,
    make_location,
    make_product,
    make_unit_of_measure,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


async def _setup(db_session, company_name="Empresa Test"):
    company = await make_company(db_session, razon_social=company_name)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, location, unit, nombre="Harina")
    admin, roles = await _admin(db_session, company, location)
    return company, location, product, unit, ingredient, admin, roles


def _items_payload(ingredient, unit, *, cantidad="1") -> list[dict]:
    return [
        {
            "ingredient_id": str(ingredient.id),
            "cantidad": cantidad,
            "unit_of_measure_id": str(unit.id),
            "merma_pct": "0.05",
            "es_opcional": False,
            "es_descontable": True,
        }
    ]


@pytest.mark.asyncio
async def test_admin_crea_receta_version_1(client: AsyncClient, db_session: AsyncSession) -> None:
    company, location, product, unit, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 4,
            "items": _items_payload(ingredient, unit, cantidad="2"),
        },
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["product_id"] == str(product.id)
    assert body["version"] == 1
    assert body["vigente_hasta"] is None
    assert body["rendimiento_porciones"] == 4
    assert len(body["items"]) == 1
    assert Decimal(body["items"][0]["cantidad"]) == Decimal("2")
    assert body["items"][0]["ingredient_id"] == str(ingredient.id)


@pytest.mark.asyncio
async def test_crear_receta_para_producto_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, product_a, unit_a, ingredient_a, admin_a, _ = await _setup(
        db_session, "Empresa A"
    )
    company_b, location_b, product_b, unit_b, ingredient_b, admin_b, _ = await _setup(
        db_session, "Empresa B"
    )

    response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product_a.id),
            "rendimiento_porciones": 1,
            "items": _items_payload(ingredient_b, unit_b),
        },
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_crear_receta_sin_items_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, product, unit, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/recipes",
        json={"product_id": str(product.id), "rendimiento_porciones": 1, "items": []},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_receta_con_ingrediente_inexistente_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, product, unit, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 1,
            "items": [
                {
                    "ingredient_id": str(uuid.uuid4()),
                    "cantidad": "1",
                    "unit_of_measure_id": str(unit.id),
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_receta_con_unidad_de_otra_empresa_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, product_a, unit_a, ingredient_a, admin_a, _ = await _setup(
        db_session, "Empresa A"
    )
    company_b, location_b, product_b, unit_b, ingredient_b, admin_b, _ = await _setup(
        db_session, "Empresa B"
    )

    response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product_a.id),
            "rendimiento_porciones": 1,
            "items": [
                {
                    "ingredient_id": str(ingredient_a.id),
                    "cantidad": "1",
                    "unit_of_measure_id": str(unit_b.id),
                }
            ],
        },
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_segunda_receta_para_producto_con_vigente_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, product, unit, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    payload = {
        "product_id": str(product.id),
        "rendimiento_porciones": 1,
        "items": _items_payload(ingredient, unit),
    }
    first = await client.post("/api/v1/recipes", json=payload, headers=headers)
    assert first.status_code == 201

    second = await client.post("/api/v1/recipes", json=payload, headers=headers)
    assert second.status_code == 422


@pytest.mark.asyncio
async def test_editar_receta_cierra_vigente_y_crea_version_nueva(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, product, unit, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)

    create_response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 4,
            "items": _items_payload(ingredient, unit, cantidad="2"),
        },
        headers=headers,
    )
    v1_id = create_response.json()["id"]

    update_response = await client.patch(
        f"/api/v1/recipes/{v1_id}",
        json={
            "rendimiento_porciones": 6,
            "items": _items_payload(ingredient, unit, cantidad="3"),
        },
        headers=headers,
    )
    assert update_response.status_code == 200
    v2_body = update_response.json()
    assert v2_body["id"] != v1_id
    assert v2_body["version"] == 2
    assert v2_body["vigente_hasta"] is None
    assert v2_body["rendimiento_porciones"] == 6
    assert Decimal(v2_body["items"][0]["cantidad"]) == Decimal("3")

    v1_after = await client.get(f"/api/v1/recipes/{v1_id}", headers=headers)
    assert v1_after.status_code == 200
    v1_body = v1_after.json()
    assert v1_body["vigente_hasta"] is not None
    # La versión cerrada NUNCA se muta: sigue con sus datos originales.
    assert v1_body["rendimiento_porciones"] == 4
    assert Decimal(v1_body["items"][0]["cantidad"]) == Decimal("2")


@pytest.mark.asyncio
async def test_editar_receta_ya_cerrada_da_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, product, unit, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)

    create_response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 1,
            "items": _items_payload(ingredient, unit),
        },
        headers=headers,
    )
    v1_id = create_response.json()["id"]

    await client.patch(
        f"/api/v1/recipes/{v1_id}",
        json={"rendimiento_porciones": 2, "items": _items_payload(ingredient, unit)},
        headers=headers,
    )

    # Reintentar PATCH sobre la v1, que ya no está vigente.
    retry_response = await client.patch(
        f"/api/v1/recipes/{v1_id}",
        json={"rendimiento_porciones": 3, "items": _items_payload(ingredient, unit)},
        headers=headers,
    )
    assert retry_response.status_code == 409


@pytest.mark.asyncio
async def test_listar_recetas_por_defecto_solo_muestra_vigentes(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, product, unit, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)

    create_response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 1,
            "items": _items_payload(ingredient, unit),
        },
        headers=headers,
    )
    v1_id = create_response.json()["id"]
    await client.patch(
        f"/api/v1/recipes/{v1_id}",
        json={"rendimiento_porciones": 2, "items": _items_payload(ingredient, unit)},
        headers=headers,
    )

    default_list = await client.get(
        "/api/v1/recipes", params={"product_id": str(product.id)}, headers=headers
    )
    assert default_list.json()["total"] == 1
    assert default_list.json()["items"][0]["version"] == 2

    full_history = await client.get(
        "/api/v1/recipes",
        params={"product_id": str(product.id), "incluir_historial": "true"},
        headers=headers,
    )
    assert full_history.json()["total"] == 2


@pytest.mark.asyncio
async def test_versionado_receta_no_cambia_costo_de_venta_historica(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Mismo principio de precio histórico fijo que `order_items.precio_unitario`
    (10_MODULE_04_SPEC.md §E.1): una venta que capturó `recipe_id` de una
    versión específica no cambia de costo aunque la receta se edite después
    — porque "editar" nunca muta la versión ya usada, crea una nueva."""
    company, location, product, unit, ingredient, admin, roles = await _setup(db_session)
    headers = auth_header_for(admin)

    create_response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 4,
            "items": _items_payload(ingredient, unit, cantidad="2"),
        },
        headers=headers,
    )
    sold_recipe_id = create_response.json()["id"]

    # Simula lo que send_to_kitchen (Incremento 3) hará: fija el recipe_id
    # vigente en el momento de la venta sobre un order_item real.
    order = Order(
        id=uuid.uuid4(),
        company_id=company.id,
        location_id=location.id,
        table_id=None,
        tipo="mostrador",
        numero_diario=1,
        client_request_id=uuid.uuid4(),
        estado_servicio="abierta",
        usuario_id=admin.id,
        total=Decimal("0"),
        descuento_total=Decimal("0"),
        propina_total=Decimal("0"),
    )
    db_session.add(order)
    await db_session.flush()
    order_item = OrderItem(
        id=uuid.uuid4(),
        order_id=order.id,
        product_id=product.id,
        client_request_id=uuid.uuid4(),
        cantidad=Decimal("1"),
        precio_unitario=product.precio_venta,
        estado="nuevo",
        recipe_id=uuid.UUID(sold_recipe_id),
    )
    db_session.add(order_item)
    await db_session.flush()

    # Ahora se edita la receta: cambia cantidad de 2 a 10.
    edit_response = await client.patch(
        f"/api/v1/recipes/{sold_recipe_id}",
        json={
            "rendimiento_porciones": 4,
            "items": _items_payload(ingredient, unit, cantidad="10"),
        },
        headers=headers,
    )
    assert edit_response.status_code == 200

    # El order_item sigue apuntando a la misma versión (nadie la migró).
    refreshed_item = (
        await db_session.execute(select(OrderItem).where(OrderItem.id == order_item.id))
    ).scalar_one()
    assert str(refreshed_item.recipe_id) == sold_recipe_id

    # Y esa versión histórica sigue con su cantidad original: el costo de
    # la venta ya realizada no cambia retroactivamente.
    sold_recipe_response = await client.get(
        f"/api/v1/recipes/{sold_recipe_id}", headers=headers
    )
    assert sold_recipe_response.status_code == 200
    sold_body = sold_recipe_response.json()
    assert sold_body["vigente_hasta"] is not None
    assert Decimal(sold_body["items"][0]["cantidad"]) == Decimal("2")
