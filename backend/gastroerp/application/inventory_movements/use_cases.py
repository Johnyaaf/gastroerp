"""
Caso de uso de solo lectura de inventory_movements (10_MODULE_04_SPEC.md
v1.7 §K.4, §K.6, Incrementos 4 y 5). Sin escritura manual: los únicos
escritores son `send_to_kitchen`/`cancel_item`/`cancel_order`
(`application/orders/use_cases.py`, Incrementos 3 y 5) — categoría B
(ajustes manuales, conteo físico) sigue fuera de alcance.

`InventoryMovement` no tiene `company_id`/`location_id`/`ingredient_id`
propios en el modelo — se derivan vía `ingredient_stock_id ->
ingredient_stocks.{ingredient_id,location_id}` y
`ingredient_stocks.ingredient_id -> ingredients.company_id` (mismo motivo
por el que `inventory_movements.ingredient_stock_id` apunta a
`ingredient_stocks` y no a `ingredients` directamente, §D: de ahí se
deriva el local real sin ambigüedad). El `JOIN` para filtrar ya resolvía
esto internamente — el Incremento 5 solo agrega `ingredient_id`/
`location_id` al `SELECT` para que la capa API los pueda exponer en
`InventoryMovementResponse` sin una segunda consulta por fila.
"""

import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.domain.ingredients.models import Ingredient, IngredientStock
from gastroerp.domain.inventory_movements.models import InventoryMovement


async def list_inventory_movements(
    session: AsyncSession,
    actor: AuthContext,
    *,
    ingredient_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    tipo: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[InventoryMovement, uuid.UUID, uuid.UUID]], int]:
    filters = [Ingredient.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(IngredientStock.location_id.in_(actor.location_ids))
    if ingredient_id is not None:
        filters.append(IngredientStock.ingredient_id == ingredient_id)
    if location_id is not None:
        filters.append(IngredientStock.location_id == location_id)
    if tipo is not None:
        filters.append(InventoryMovement.tipo == tipo)
    if fecha_desde is not None:
        filters.append(func.date(InventoryMovement.created_at) >= fecha_desde)
    if fecha_hasta is not None:
        filters.append(func.date(InventoryMovement.created_at) <= fecha_hasta)

    total = (
        await session.execute(
            select(func.count())
            .select_from(InventoryMovement)
            .join(IngredientStock)
            .join(Ingredient)
            .where(*filters)
        )
    ).scalar_one()
    stmt = (
        select(InventoryMovement, IngredientStock.ingredient_id, IngredientStock.location_id)
        .join(IngredientStock)
        .join(Ingredient)
        .where(*filters)
        .order_by(InventoryMovement.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(stmt)).all()
    return [(movement, ingredient_id, location_id) for movement, ingredient_id, location_id in rows], total
