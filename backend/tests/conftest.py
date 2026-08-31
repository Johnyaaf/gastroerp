"""
Infraestructura de tests de integración con base de datos PostgreSQL real
(02_ARCHITECTURE.md §4: "tests de integración de API con base de datos de
test real, no mock"). Usa `gastroerp_test`, una base de datos separada de la
de desarrollo (`gastroerp`).

El esquema de `gastroerp_test` se crea una sola vez corriendo las migraciones
de Alembic contra ella (ver README de tests / entrega del incremento) — no se
crea dinámicamente en cada corrida de pytest, para no acoplar el ciclo de vida
del event loop de pytest-asyncio con la creación del esquema.

Cada test corre dentro de una transacción real que se revierte al finalizar
(patrón SAVEPOINT de SQLAlchemy vía `join_transaction_mode="create_savepoint"`),
lo que permite que los casos de uso llamen `session.commit()` normalmente sin
que eso afecte el aislamiento entre tests.
"""

import re
import uuid
from collections.abc import AsyncGenerator
from datetime import date, datetime
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from gastroerp.core.config import get_settings
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.cash.models import CashRegister
from gastroerp.domain.categories.models import Category
from gastroerp.domain.companies.models import Company
from gastroerp.domain.companies.validators import compute_check_digit
from gastroerp.domain.ingredients.models import Ingredient, IngredientStock
from gastroerp.domain.kitchen_stations.models import KitchenStation
from gastroerp.domain.locations.models import Location
from gastroerp.domain.payment_methods.models import PaymentMethod
from gastroerp.domain.products.models import Product
from gastroerp.domain.purchase_orders.models import PurchaseItem, PurchaseOrder
from gastroerp.domain.purchases.models import Purchase, PurchaseReceiptItem
from gastroerp.domain.recipes.models import Recipe, RecipeItem
from gastroerp.domain.roles.models import Role
from gastroerp.domain.suppliers.models import Supplier
from gastroerp.domain.tables.models import Table
from gastroerp.domain.units_of_measure.models import UnitOfMeasure
from gastroerp.domain.users.models import User, UserLocation
from gastroerp.infrastructure.db.seed import (
    seed_cancellation_reasons,
    seed_company_roles_and_permissions,
)
from gastroerp.infrastructure.db.session import get_db_session
from gastroerp.infrastructure.security.password import hash_password
from gastroerp.infrastructure.security.tokens import AccessTokenClaims, create_access_token
from gastroerp.main import gastroerp


_rut_counter = 0


def make_valid_rut() -> str:
    """Genera un RUT chileno con dígito verificador módulo 11 real,
    distinto en cada llamada (para no chocar con la constraint UNIQUE)."""
    global _rut_counter
    _rut_counter += 1
    number = 10_000_000 + _rut_counter
    return f"{number}-{compute_check_digit(number)}"


def _test_database_url(base_url: str) -> str:
    return re.sub(r"/[^/]+$", "/gastroerp_test", base_url)


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    url = _test_database_url(get_settings().database_url)
    engine = create_async_engine(url)
    async with engine.connect() as connection:
        await connection.begin()
        async with AsyncSession(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session:
            yield session
        await connection.rollback()
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_db_session() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    gastroerp.dependency_overrides[get_db_session] = _override_get_db_session
    transport = ASGITransport(app=gastroerp)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    gastroerp.dependency_overrides.clear()


# --------------------------------------------------------------------------
# Factories
# --------------------------------------------------------------------------


async def make_company(session: AsyncSession, *, razon_social: str = "Restaurante Test") -> Company:
    company = Company(
        id=uuid.uuid4(),
        razon_social=razon_social,
        rut=make_valid_rut(),
        plan="lite",
        activo=True,
    )
    session.add(company)
    await session.flush()
    return company


async def seed_global_catalogs(session: AsyncSession) -> None:
    await seed_cancellation_reasons(session)


async def make_location(session: AsyncSession, company: Company, *, nombre: str = "Local Centro") -> Location:
    location = Location(id=uuid.uuid4(), company_id=company.id, nombre=nombre)
    session.add(location)
    await session.flush()
    return location


async def make_category(
    session: AsyncSession, company: Company, *, nombre: str = "Categoría Test"
) -> Category:
    category = Category(id=uuid.uuid4(), company_id=company.id, nombre=nombre)
    session.add(category)
    await session.flush()
    return category


async def make_kitchen_station(
    session: AsyncSession, location: Location, *, nombre: str = "Cocina"
) -> KitchenStation:
    station = KitchenStation(id=uuid.uuid4(), location_id=location.id, nombre=nombre)
    session.add(station)
    await session.flush()
    return station


async def make_table(
    session: AsyncSession,
    location: Location,
    *,
    numero: int = 1,
    capacidad: int = 4,
    estado: str = "libre",
) -> Table:
    table = Table(
        id=uuid.uuid4(),
        location_id=location.id,
        numero=numero,
        capacidad=capacidad,
        estado=estado,
        activo=True,
    )
    session.add(table)
    await session.flush()
    return table


async def make_cash_register(
    session: AsyncSession,
    company: Company,
    location: Location,
    *,
    nombre: str = "Caja Principal",
    activo: bool = True,
) -> CashRegister:
    register = CashRegister(
        id=uuid.uuid4(),
        company_id=company.id,
        location_id=location.id,
        nombre=nombre,
        activo=activo,
    )
    session.add(register)
    await session.flush()
    return register


async def make_product(
    session: AsyncSession,
    company: Company,
    category: Category,
    *,
    nombre: str = "Producto Test",
    sku: str | None = None,
    precio_venta: Decimal = Decimal("1000"),
    requiere_preparacion: bool = False,
    tiene_receta: bool = False,
) -> Product:
    product = Product(
        id=uuid.uuid4(),
        company_id=company.id,
        category_id=category.id,
        kitchen_station_id=None,
        nombre=nombre,
        sku=sku or f"SKU-{uuid.uuid4().hex[:8]}",
        precio_venta=precio_venta,
        tiene_receta=tiene_receta,
        requiere_preparacion=requiere_preparacion,
        activo=True,
        disponible=True,
    )
    session.add(product)
    await session.flush()
    return product


async def make_payment_method(
    session: AsyncSession,
    company: Company,
    *,
    nombre: str = "Efectivo",
    tipo: str = "efectivo",
    activo: bool = True,
) -> PaymentMethod:
    payment_method = PaymentMethod(
        id=uuid.uuid4(), company_id=company.id, nombre=nombre, tipo=tipo, activo=activo
    )
    session.add(payment_method)
    await session.flush()
    return payment_method


async def make_unit_of_measure(
    session: AsyncSession, company: Company, *, nombre: str = "kg", activo: bool = True
) -> UnitOfMeasure:
    unit = UnitOfMeasure(id=uuid.uuid4(), company_id=company.id, nombre=nombre, activo=activo)
    session.add(unit)
    await session.flush()
    return unit


async def make_ingredient(
    session: AsyncSession,
    company: Company,
    unit: UnitOfMeasure,
    *,
    nombre: str = "Tomate",
    activo: bool = True,
) -> Ingredient:
    """Company-scoped desde 10_MODULE_04_SPEC.md v1.3 (corrección post-
    Incremento 2) — sin `location_id`/campos de stock, ver `make_ingredient_stock`
    para la fila location-scoped correspondiente."""
    ingredient = Ingredient(
        id=uuid.uuid4(),
        company_id=company.id,
        nombre=nombre,
        unit_of_measure_id=unit.id,
        activo=activo,
    )
    session.add(ingredient)
    await session.flush()
    return ingredient


async def make_ingredient_stock(
    session: AsyncSession,
    ingredient: Ingredient,
    location: Location,
    *,
    stock_actual: Decimal = Decimal("0"),
    costo_promedio_ponderado: Decimal = Decimal("0"),
    stock_minimo: Decimal = Decimal("0"),
) -> IngredientStock:
    stock = IngredientStock(
        id=uuid.uuid4(),
        ingredient_id=ingredient.id,
        location_id=location.id,
        stock_actual=stock_actual,
        costo_promedio_ponderado=costo_promedio_ponderado,
        stock_minimo=stock_minimo,
    )
    session.add(stock)
    await session.flush()
    return stock


async def make_recipe(
    session: AsyncSession,
    product: Product,
    *,
    version: int = 1,
    rendimiento_porciones: int = 1,
    vigente_hasta: datetime | None = None,
) -> Recipe:
    recipe = Recipe(
        id=uuid.uuid4(),
        product_id=product.id,
        version=version,
        rendimiento_porciones=rendimiento_porciones,
        vigente_hasta=vigente_hasta,
    )
    session.add(recipe)
    await session.flush()
    return recipe


async def make_recipe_item(
    session: AsyncSession,
    recipe: Recipe,
    ingredient: Ingredient,
    unit: UnitOfMeasure,
    *,
    cantidad: Decimal = Decimal("1"),
    merma_pct: Decimal = Decimal("0"),
    es_opcional: bool = False,
    es_descontable: bool = True,
) -> RecipeItem:
    item = RecipeItem(
        id=uuid.uuid4(),
        recipe_id=recipe.id,
        ingredient_id=ingredient.id,
        cantidad=cantidad,
        unit_of_measure_id=unit.id,
        merma_pct=merma_pct,
        es_opcional=es_opcional,
        es_descontable=es_descontable,
    )
    session.add(item)
    await session.flush()
    return item


async def make_supplier(
    session: AsyncSession,
    company: Company,
    *,
    nombre: str = "Distribuidora Test",
    rut: str | None = None,
    condiciones_pago: str | None = None,
    activo: bool = True,
) -> Supplier:
    supplier = Supplier(
        id=uuid.uuid4(),
        company_id=company.id,
        nombre=nombre,
        rut=rut or make_valid_rut(),
        condiciones_pago=condiciones_pago,
        activo=activo,
    )
    session.add(supplier)
    await session.flush()
    return supplier


async def make_purchase_order(
    session: AsyncSession,
    company: Company,
    location: Location,
    supplier: Supplier,
    usuario_id: uuid.UUID,
    *,
    estado: str = "borrador",
    fecha: date | None = None,
) -> PurchaseOrder:
    order = PurchaseOrder(
        id=uuid.uuid4(),
        company_id=company.id,
        location_id=location.id,
        supplier_id=supplier.id,
        usuario_id=usuario_id,
        estado=estado,
        fecha=fecha or date.today(),
    )
    session.add(order)
    await session.flush()
    return order


async def make_purchase_item(
    session: AsyncSession,
    purchase_order: PurchaseOrder,
    ingredient: Ingredient,
    *,
    cantidad_pedida: Decimal = Decimal("10"),
    costo_unitario_estimado: Decimal = Decimal("500"),
) -> PurchaseItem:
    item = PurchaseItem(
        id=uuid.uuid4(),
        purchase_order_id=purchase_order.id,
        ingredient_id=ingredient.id,
        cantidad_pedida=cantidad_pedida,
        costo_unitario_estimado=costo_unitario_estimado,
    )
    session.add(item)
    await session.flush()
    return item


async def make_purchase(
    session: AsyncSession,
    company: Company,
    location: Location,
    supplier: Supplier,
    usuario_id: uuid.UUID,
    *,
    purchase_order: PurchaseOrder | None = None,
    fecha: date | None = None,
    numero_documento: str | None = None,
) -> Purchase:
    purchase = Purchase(
        id=uuid.uuid4(),
        purchase_order_id=purchase_order.id if purchase_order else None,
        company_id=company.id,
        location_id=location.id,
        supplier_id=supplier.id,
        usuario_id=usuario_id,
        fecha=fecha or date.today(),
        numero_documento=numero_documento,
    )
    session.add(purchase)
    await session.flush()
    return purchase


async def make_purchase_receipt_item(
    session: AsyncSession,
    purchase: Purchase,
    ingredient: Ingredient,
    *,
    cantidad_recibida: Decimal = Decimal("10"),
    costo_unitario_real: Decimal = Decimal("500"),
    cantidad_devuelta: Decimal = Decimal("0"),
) -> PurchaseReceiptItem:
    item = PurchaseReceiptItem(
        id=uuid.uuid4(),
        purchase_id=purchase.id,
        ingredient_id=ingredient.id,
        cantidad_recibida=cantidad_recibida,
        costo_unitario_real=costo_unitario_real,
        cantidad_devuelta=cantidad_devuelta,
    )
    session.add(item)
    await session.flush()
    return item


async def get_cancellation_reason(session: AsyncSession, *, codigo: str = "otro") -> CancellationReason:
    stmt = select(CancellationReason).where(CancellationReason.codigo == codigo)
    return (await session.execute(stmt)).scalar_one()


async def seed_company(session: AsyncSession, company: Company) -> dict[str, Role]:
    await seed_company_roles_and_permissions(session, company.id)
    from sqlalchemy import select

    rows = (
        await session.execute(select(Role).where(Role.company_id == company.id))
    ).scalars().all()
    return {r.code: r for r in rows}


async def make_user(
    session: AsyncSession,
    company: Company,
    role: Role,
    locations: list[Location],
    *,
    email: str | None = None,
    password: str = "clave-segura-123",
    nombre: str = "Usuario Test",
    activo: bool = True,
) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        company_id=company.id,
        role_id=role.id,
        email=email or f"{uuid.uuid4().hex[:10]}@test.com",
        password_hash=hash_password(password),
        nombre=nombre,
        activo=activo,
    )
    session.add(user)
    await session.flush()
    for location in locations:
        session.add(UserLocation(id=uuid.uuid4(), user_id=user.id, location_id=location.id))
    await session.flush()
    return user, password


def auth_header_for(user: User) -> dict[str, str]:
    token = create_access_token(
        AccessTokenClaims(
            sub=user.id, email=user.email, company_id=user.company_id, role_id=user.role_id
        )
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
