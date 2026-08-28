"""
Test de concurrencia REAL contra PostgreSQL (10_MODULE_04_SPEC.md v1.3 §J,
obligatorio): dos ventas simultáneas consumiendo el mismo `ingredient_stock`
(mismo ingrediente + mismo local) — ninguna actualización de stock debe
perderse. Mismo patrón que `tests/api/test_orders_concurrency.py` (sesión/
conexión propia por tarea concurrente, `real_seed` con cleanup manual): el
fixture `db_session` del resto de la suite comparte una única conexión
envuelta en SAVEPOINT, inútil para ejercitar el `SELECT ... FOR UPDATE`
real sobre `ingredient_stocks` bajo carga concurrente.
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
from gastroerp.application.orders.dto import CreateOrderInput, CreateOrderItemInput
from gastroerp.core.config import get_settings
from gastroerp.domain.categories.models import Category
from gastroerp.domain.companies.models import Company
from gastroerp.domain.ingredients.models import Ingredient, IngredientStock
from gastroerp.domain.inventory_movements.models import InventoryMovement
from gastroerp.domain.locations.models import Location
from gastroerp.domain.products.models import Product
from gastroerp.domain.recipes.models import Recipe, RecipeItem
from gastroerp.domain.roles.models import Role
from gastroerp.domain.units_of_measure.models import UnitOfMeasure
from gastroerp.domain.users.models import User, UserLocation
from gastroerp.infrastructure.db.seed import seed_cancellation_reasons, seed_company_roles_and_permissions
from gastroerp.infrastructure.security.password import hash_password
from tests.conftest import _test_database_url, make_valid_rut


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest_asyncio.fixture
async def real_seed_with_recipe() -> AsyncGenerator[tuple, None]:
    url = _test_database_url(get_settings().database_url)
    engine = create_async_engine(url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    async with session_factory() as session:
        company = Company(
            id=uuid.uuid4(), razon_social="Concurrencia Inventario", rut=make_valid_rut(),
            plan="lite", activo=True,
        )
        session.add(company)
        await session.flush()

        location = Location(id=uuid.uuid4(), company_id=company.id, nombre="Local Concurrencia")
        session.add(location)

        category = Category(id=uuid.uuid4(), company_id=company.id, nombre="Categoría Concurrencia")
        session.add(category)
        await session.flush()

        unit = UnitOfMeasure(id=uuid.uuid4(), company_id=company.id, nombre="kg", activo=True)
        session.add(unit)
        await session.flush()

        ingredient = Ingredient(
            id=uuid.uuid4(), company_id=company.id, nombre="Harina Concurrencia",
            unit_of_measure_id=unit.id, activo=True,
        )
        session.add(ingredient)

        product = Product(
            id=uuid.uuid4(),
            company_id=company.id,
            category_id=category.id,
            kitchen_station_id=None,
            nombre="Producto Concurrencia",
            sku=f"SKU-{uuid.uuid4().hex[:8]}",
            precio_venta=Decimal("1000"),
            tiene_receta=True,
            requiere_preparacion=False,
            activo=True,
            disponible=True,
        )
        session.add(product)
        await session.flush()

        recipe = Recipe(
            id=uuid.uuid4(), product_id=product.id, version=1, vigente_hasta=None,
            rendimiento_porciones=1,
        )
        session.add(recipe)
        await session.flush()

        recipe_item = RecipeItem(
            id=uuid.uuid4(), recipe_id=recipe.id, ingredient_id=ingredient.id,
            cantidad=Decimal("1"), unit_of_measure_id=unit.id, merma_pct=Decimal("0"),
            es_opcional=False, es_descontable=True,
        )
        session.add(recipe_item)

        await seed_cancellation_reasons(session)
        await seed_company_roles_and_permissions(session, company.id)
        roles_by_code = {
            r.code: r
            for r in (
                await session.execute(select(Role).where(Role.company_id == company.id))
            ).scalars().all()
        }

        admin_user = User(
            id=uuid.uuid4(), company_id=company.id, role_id=roles_by_code["ADMIN"].id,
            email=f"{uuid.uuid4().hex[:10]}@test.com", password_hash=hash_password("clave-segura-123"),
            nombre="Admin Concurrencia", activo=True,
        )
        session.add(admin_user)
        await session.flush()
        session.add(UserLocation(id=uuid.uuid4(), user_id=admin_user.id, location_id=location.id))

        await session.commit()

    yield engine, session_factory, company.id, location.id, product.id, ingredient.id, admin_user.id

    async with session_factory() as session:
        await session.execute(
            text(
                "DELETE FROM inventory_movements WHERE ingredient_stock_id IN "
                "(SELECT id FROM ingredient_stocks WHERE ingredient_id = :iid)"
            ),
            {"iid": ingredient.id},
        )
        await session.execute(
            text("DELETE FROM ingredient_stocks WHERE ingredient_id = :iid"), {"iid": ingredient.id}
        )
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
            text("DELETE FROM recipe_items WHERE recipe_id = :rid"), {"rid": recipe.id}
        )
        await session.execute(text("DELETE FROM recipes WHERE id = :rid"), {"rid": recipe.id})
        await session.execute(text("DELETE FROM products WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(text("DELETE FROM ingredients WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(
            text("DELETE FROM units_of_measure WHERE company_id = :cid"), {"cid": company.id}
        )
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


@pytest.mark.asyncio
async def test_dos_ventas_simultaneas_consumiendo_el_mismo_ingredient_stock_no_pierden_actualizacion(
    real_seed_with_recipe,
) -> None:
    engine, session_factory, company_id, location_id, product_id, ingredient_id, admin_user_id = (
        real_seed_with_recipe
    )
    n = 8

    async def _sell_and_send_to_kitchen() -> uuid.UUID:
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
            await use_cases.send_to_kitchen(session, actor, order.id, item_id)
            return item_id

    item_ids = await asyncio.gather(*[_sell_and_send_to_kitchen() for _ in range(n)])
    assert len(set(item_ids)) == n

    async with session_factory() as session:
        stock = (
            await session.execute(
                select(IngredientStock).where(
                    IngredientStock.ingredient_id == ingredient_id,
                    IngredientStock.location_id == location_id,
                )
            )
        ).scalar_one()
        # n ventas * 1 unidad cada una, merma_pct=0, cantidad=1 -> se descuenta
        # exactamente n en total. Si alguna actualización se hubiera perdido
        # (dos transacciones leyendo el mismo stock_anterior sin bloqueo real),
        # el resultado sería mayor a 0 - n.
        assert stock.stock_actual == Decimal("0") - Decimal(n)

        movements = list(
            (
                await session.execute(
                    select(InventoryMovement).where(
                        InventoryMovement.ingredient_stock_id == stock.id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(movements) == n
        assert all(m.tipo == "VENTA_CONSUMO_RECETA" for m in movements)
