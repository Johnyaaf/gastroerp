"""
Prueba, a nivel de integridad real de base de datos, que las 3 FK agregadas
en el Incremento 2 del Módulo 04 (10_MODULE_04_SPEC.md v1.2 §D) ahora
rechazan un id inexistente — antes de este incremento estas 3 columnas eran
UUID simples sin ninguna validación, un insert con cualquier UUID (existente
o no) se aceptaba silenciosamente. Se inserta directo vía el ORM (bypass de
cualquier validación de application/) para probar la constraint de la base,
no la validación de la capa de aplicación.
"""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup
from gastroerp.domain.orders.models import Order, OrderItem
from gastroerp.domain.products.models import ProductVariant
from tests.conftest import make_category, make_company, make_location, make_product, make_user, seed_company


@pytest.mark.asyncio
async def test_product_variants_recipe_id_rechaza_id_inexistente(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)

    variant = ProductVariant(
        id=uuid.uuid4(),
        product_id=product.id,
        nombre="Variante con receta inexistente",
        recipe_id=uuid.uuid4(),
        activo=True,
    )
    db_session.add(variant)
    with pytest.raises(IntegrityError):
        await db_session.flush()


@pytest.mark.asyncio
async def test_modifiers_ingredient_id_rechaza_id_inexistente(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    group = ModifierGroup(
        id=uuid.uuid4(),
        company_id=company.id,
        nombre="Extras",
        tipo_seleccion="multiple",
        obligatorio=False,
        min_selecciones=0,
        max_selecciones=3,
        activo=True,
    )
    db_session.add(group)
    await db_session.flush()

    modifier = Modifier(
        id=uuid.uuid4(),
        modifier_group_id=group.id,
        nombre="Con ingrediente inexistente",
        precio_adicional=Decimal("0"),
        ingredient_id=uuid.uuid4(),
        activo=True,
    )
    db_session.add(modifier)
    with pytest.raises(IntegrityError):
        await db_session.flush()


@pytest.mark.asyncio
async def test_order_items_recipe_id_rechaza_id_inexistente(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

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

    item = OrderItem(
        id=uuid.uuid4(),
        order_id=order.id,
        product_id=product.id,
        client_request_id=uuid.uuid4(),
        cantidad=Decimal("1"),
        precio_unitario=product.precio_venta,
        estado="nuevo",
        recipe_id=uuid.uuid4(),
    )
    db_session.add(item)
    with pytest.raises(IntegrityError):
        await db_session.flush()
