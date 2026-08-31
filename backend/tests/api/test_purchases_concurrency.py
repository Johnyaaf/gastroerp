"""
Test de concurrencia REAL contra PostgreSQL (12_MODULE_05_SPEC.md v1.1 §K,
obligatorio): dos (u ocho) recepciones simultáneas del mismo
`ingredient_stock` (mismo ingrediente + mismo local) — ni `stock_actual`
ni `costo_promedio_ponderado` deben perderse bajo carrera. Mismo patrón
que `tests/api/test_inventory_consumption_concurrency.py` (sesión/conexión
propia por tarea concurrente, seed real con cleanup manual): el fixture
`db_session` del resto de la suite comparte una única conexión envuelta en
SAVEPOINT, inútil para ejercitar el `SELECT ... FOR UPDATE` real sobre
`ingredient_stocks` bajo carga concurrente.

Todas las recepciones concurrentes usan el MISMO `costo_unitario_real` a
propósito: con un único precio, el CPP final es matemáticamente
independiente del orden de intercalado real de las N transacciones
concurrentes (promediar N veces el mismo número siempre da ese mismo
número) — permite afirmar un valor final exacto sin depender de qué
transacción ganó la carrera primero, la misma garantía que
`test_inventory_consumption_concurrency.py` obtiene para el stock
descontado.
"""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import date
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from gastroerp.application.auth.context import load_auth_context
from gastroerp.application.purchases import use_cases
from gastroerp.application.purchases.dto import CreatePurchaseInput, PurchaseReceiptItemInput
from gastroerp.core.config import get_settings
from gastroerp.domain.companies.models import Company
from gastroerp.domain.ingredients.models import Ingredient, IngredientStock
from gastroerp.domain.inventory_movements.models import InventoryMovement
from gastroerp.domain.locations.models import Location
from gastroerp.domain.roles.models import Role
from gastroerp.domain.suppliers.models import Supplier
from gastroerp.domain.units_of_measure.models import UnitOfMeasure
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
            id=uuid.uuid4(), razon_social="Concurrencia Compras", rut=make_valid_rut(),
            plan="lite", activo=True,
        )
        session.add(company)
        await session.flush()

        location = Location(id=uuid.uuid4(), company_id=company.id, nombre="Local Concurrencia")
        session.add(location)

        supplier = Supplier(
            id=uuid.uuid4(), company_id=company.id, nombre="Proveedor Concurrencia",
            rut=make_valid_rut(), condiciones_pago=None, activo=True,
        )
        session.add(supplier)

        unit = UnitOfMeasure(id=uuid.uuid4(), company_id=company.id, nombre="kg", activo=True)
        session.add(unit)
        await session.flush()

        ingredient = Ingredient(
            id=uuid.uuid4(), company_id=company.id, nombre="Harina Concurrencia",
            unit_of_measure_id=unit.id, activo=True,
        )
        session.add(ingredient)
        await session.flush()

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

    yield engine, session_factory, company.id, location.id, supplier.id, ingredient.id, admin_user.id

    async with session_factory() as session:
        await session.execute(
            text(
                "DELETE FROM inventory_movements WHERE ingredient_stock_id IN "
                "(SELECT id FROM ingredient_stocks WHERE ingredient_id = :iid)"
            ),
            {"iid": ingredient.id},
        )
        await session.execute(
            text(
                "DELETE FROM purchase_receipt_items WHERE purchase_id IN "
                "(SELECT id FROM purchases WHERE company_id = :cid)"
            ),
            {"cid": company.id},
        )
        await session.execute(text("DELETE FROM purchases WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(
            text("DELETE FROM ingredient_stocks WHERE ingredient_id = :iid"), {"iid": ingredient.id}
        )
        await session.execute(text("DELETE FROM ingredients WHERE company_id = :cid"), {"cid": company.id})
        await session.execute(
            text("DELETE FROM units_of_measure WHERE company_id = :cid"), {"cid": company.id}
        )
        await session.execute(text("DELETE FROM suppliers WHERE company_id = :cid"), {"cid": company.id})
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
async def test_recepciones_simultaneas_del_mismo_ingrediente_no_pierden_stock_ni_cpp(
    real_seed,
) -> None:
    engine, session_factory, company_id, location_id, supplier_id, ingredient_id, admin_user_id = (
        real_seed
    )
    n = 8
    cantidad_por_recepcion = Decimal("10")
    precio_unico = Decimal("500")

    async def _receive() -> uuid.UUID:
        async with session_factory() as session:
            actor = await load_auth_context(session, admin_user_id)
            detail = await use_cases.create_purchase(
                session,
                actor,
                CreatePurchaseInput(
                    location_id=location_id,
                    supplier_id=supplier_id,
                    fecha=date.today(),
                    items=[
                        PurchaseReceiptItemInput(
                            ingredient_id=ingredient_id,
                            cantidad_recibida=cantidad_por_recepcion,
                            costo_unitario_real=precio_unico,
                        )
                    ],
                ),
            )
            return detail.purchase.id

    purchase_ids = await asyncio.gather(*[_receive() for _ in range(n)])
    assert len(set(purchase_ids)) == n

    async with session_factory() as session:
        stock = (
            await session.execute(
                select(IngredientStock).where(
                    IngredientStock.ingredient_id == ingredient_id,
                    IngredientStock.location_id == location_id,
                )
            )
        ).scalar_one()
        # n recepciones * 10 cada una -> exactamente n*10 si ninguna
        # actualización se perdió (dos transacciones leyendo el mismo
        # stock_anterior sin el SELECT FOR UPDATE real se pisarían entre sí,
        # dejando el resultado por debajo de n*10).
        assert stock.stock_actual == cantidad_por_recepcion * n
        # Mismo precio en las n recepciones -> el CPP final converge
        # exactamente a ese precio sin importar el orden de intercalado real.
        assert stock.costo_promedio_ponderado == precio_unico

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
        assert all(m.tipo == "COMPRA" for m in movements)
        receipt_item_ids = {m.purchase_receipt_item_id for m in movements}
        assert None not in receipt_item_ids
        assert len(receipt_item_ids) == n
