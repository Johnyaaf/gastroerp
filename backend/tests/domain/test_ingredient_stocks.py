"""
Tests de la tabla `ingredient_stocks` (10_MODULE_04_SPEC.md v1.3 §D,
corrección real post-Incremento 2): separa el *stock físico* por local de
la *definición* del ingrediente (ahora company-scoped en `ingredients`).
El consumo real (crear/actualizar filas de `ingredient_stocks` al vender)
es Incremento 3 — acá solo se prueba que la tabla, sus FK y el `UNIQUE
(ingredient_id, location_id)` funcionan a nivel de base de datos real.
"""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.ingredients.models import IngredientStock
from tests.conftest import (
    make_company,
    make_ingredient,
    make_ingredient_stock,
    make_location,
    make_unit_of_measure,
)


@pytest.mark.asyncio
async def test_crear_ingredient_stock_para_ingrediente_y_local(
    db_session: AsyncSession,
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)

    stock = await make_ingredient_stock(
        db_session, ingredient, location, stock_actual=Decimal("10"), stock_minimo=Decimal("2")
    )

    fetched = (
        await db_session.execute(select(IngredientStock).where(IngredientStock.id == stock.id))
    ).scalar_one()
    assert fetched.ingredient_id == ingredient.id
    assert fetched.location_id == location.id
    assert fetched.stock_actual == Decimal("10")
    assert fetched.stock_minimo == Decimal("2")


@pytest.mark.asyncio
async def test_mismo_ingrediente_en_dos_locales_distintos_es_valido(
    db_session: AsyncSession,
) -> None:
    """Justamente lo que la corrección v1.3 habilita: un ingrediente
    company-scoped puede tener stock físico independiente en cada local."""
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)

    await make_ingredient_stock(db_session, ingredient, location_1, stock_actual=Decimal("5"))
    await make_ingredient_stock(db_session, ingredient, location_2, stock_actual=Decimal("20"))

    rows = (
        await db_session.execute(
            select(IngredientStock).where(IngredientStock.ingredient_id == ingredient.id)
        )
    ).scalars().all()
    assert {r.location_id for r in rows} == {location_1.id, location_2.id}


@pytest.mark.asyncio
async def test_ingredient_stock_duplicado_mismo_ingrediente_y_local_es_rechazado(
    db_session: AsyncSession,
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)

    await make_ingredient_stock(db_session, ingredient, location)

    duplicate = IngredientStock(
        id=uuid.uuid4(),
        ingredient_id=ingredient.id,
        location_id=location.id,
        stock_actual=Decimal("0"),
        costo_promedio_ponderado=Decimal("0"),
        stock_minimo=Decimal("0"),
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        await db_session.flush()


@pytest.mark.asyncio
async def test_ingredient_stock_con_ingredient_id_inexistente_es_rechazado(
    db_session: AsyncSession,
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)

    stock = IngredientStock(
        id=uuid.uuid4(),
        ingredient_id=uuid.uuid4(),
        location_id=location.id,
        stock_actual=Decimal("0"),
        costo_promedio_ponderado=Decimal("0"),
        stock_minimo=Decimal("0"),
    )
    db_session.add(stock)
    with pytest.raises(IntegrityError):
        await db_session.flush()


@pytest.mark.asyncio
async def test_ingredient_stock_con_location_id_inexistente_es_rechazado(
    db_session: AsyncSession,
) -> None:
    company = await make_company(db_session)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)

    stock = IngredientStock(
        id=uuid.uuid4(),
        ingredient_id=ingredient.id,
        location_id=uuid.uuid4(),
        stock_actual=Decimal("0"),
        costo_promedio_ponderado=Decimal("0"),
        stock_minimo=Decimal("0"),
    )
    db_session.add(stock)
    with pytest.raises(IntegrityError):
        await db_session.flush()
