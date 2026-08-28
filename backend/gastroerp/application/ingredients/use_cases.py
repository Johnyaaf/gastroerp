"""
Casos de uso de ingredientes (10_MODULE_04_SPEC.md v1.3 §D, §H).

**Corrección real post-Incremento 2** (v1.3): `Ingredient` pasó de
location-scoped a company-scoped — ver docstring de
`domain/ingredients/models.py` para el motivo completo (rompía
`recipe_items.ingredient_id` para empresas con más de un local). El CRUD
de acá ahora es company-scoped estándar, mismo patrón que
`application/units_of_measure/use_cases.py`/`application/payment_methods
/use_cases.py` — ya no hay `_get_location_in_scope`, ya no hay
`stock_actual`/`costo_promedio_ponderado`/`stock_minimo` en este CRUD (esos
campos viven en `IngredientStock`, cuya API de ajuste queda para cuando
exista un consumidor real, §K Incremento 3 — no se construye acá).
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.ingredients.dto import CreateIngredientInput, UpdateIngredientInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.ingredients.models import Ingredient, IngredientStock
from gastroerp.domain.units_of_measure.models import UnitOfMeasure


async def _write_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    accion: str,
    entidad_id: uuid.UUID,
    valor_anterior: dict | None,
    valor_nuevo: dict | None,
    ip: str | None,
) -> None:
    session.add(
        AuditLog(
            id=uuid.uuid4(),
            company_id=actor.company_id,
            usuario_id=actor.user_id,
            accion=accion,
            modulo="inventory.ingredients",
            entidad="ingredient",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _get_ingredient_or_404(
    session: AsyncSession, actor: AuthContext, ingredient_id: uuid.UUID
) -> Ingredient:
    ingredient = await session.get(Ingredient, ingredient_id)
    if ingredient is None or ingredient.company_id != actor.company_id:
        raise NotFoundError("Ingrediente no encontrado")
    return ingredient


async def _validate_unit_of_measure(
    session: AsyncSession, actor: AuthContext, unit_of_measure_id: uuid.UUID
) -> UnitOfMeasure:
    unit = await session.get(UnitOfMeasure, unit_of_measure_id)
    if unit is None or unit.company_id != actor.company_id:
        raise ValidationError("Unidad de medida no encontrada")
    return unit


async def list_ingredients(
    session: AsyncSession,
    actor: AuthContext,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Ingredient], int]:
    base_filter = Ingredient.company_id == actor.company_id
    total = (
        await session.execute(select(func.count()).select_from(Ingredient).where(base_filter))
    ).scalar_one()
    stmt = (
        select(Ingredient).where(base_filter).order_by(Ingredient.nombre).limit(limit).offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_ingredient(
    session: AsyncSession, actor: AuthContext, ingredient_id: uuid.UUID
) -> Ingredient:
    return await _get_ingredient_or_404(session, actor, ingredient_id)


async def list_ingredient_stocks(
    session: AsyncSession,
    actor: AuthContext,
    ingredient_id: uuid.UUID,
    location_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[IngredientStock], int]:
    """10_MODULE_04_SPEC.md v1.5 §K.4 (Incremento 4): primer caso de uso
    real de `inventory.view`. Aislamiento igual al resto del sistema —
    ADMIN sin restricción, el resto solo ve stock de sus locales
    autorizados (`user_locations`), mismo criterio de intersección de
    filtros que `list_ingredients` (Incremento 1) usaba antes de la
    corrección a company-scoped: `location_id` explícito es un filtro
    adicional, no reemplaza el filtro de alcance del actor."""
    await _get_ingredient_or_404(session, actor, ingredient_id)

    filters = [IngredientStock.ingredient_id == ingredient_id]
    if not actor.is_admin:
        filters.append(IngredientStock.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(IngredientStock.location_id == location_id)

    total = (
        await session.execute(select(func.count()).select_from(IngredientStock).where(*filters))
    ).scalar_one()
    stmt = (
        select(IngredientStock)
        .where(*filters)
        .order_by(IngredientStock.location_id)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def create_ingredient(
    session: AsyncSession, actor: AuthContext, data: CreateIngredientInput, ip: str | None = None
) -> Ingredient:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    await _validate_unit_of_measure(session, actor, data.unit_of_measure_id)

    ingredient = Ingredient(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        nombre=data.nombre,
        unit_of_measure_id=data.unit_of_measure_id,
        activo=True,
    )
    session.add(ingredient)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="ingredient.create",
        entidad_id=ingredient.id,
        valor_anterior=None,
        valor_nuevo={"nombre": ingredient.nombre},
        ip=ip,
    )
    await session.commit()
    return ingredient


async def update_ingredient(
    session: AsyncSession,
    actor: AuthContext,
    ingredient_id: uuid.UUID,
    data: UpdateIngredientInput,
    ip: str | None = None,
) -> Ingredient:
    ingredient = await _get_ingredient_or_404(session, actor, ingredient_id)
    valor_anterior = {"nombre": ingredient.nombre}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        ingredient.nombre = data.nombre
    if data.unit_of_measure_id is not None:
        await _validate_unit_of_measure(session, actor, data.unit_of_measure_id)
        ingredient.unit_of_measure_id = data.unit_of_measure_id

    valor_nuevo = {"nombre": ingredient.nombre}
    await _write_audit(
        session,
        actor,
        accion="ingredient.update",
        entidad_id=ingredient.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return ingredient


async def deactivate_ingredient(
    session: AsyncSession, actor: AuthContext, ingredient_id: uuid.UUID, ip: str | None = None
) -> Ingredient:
    ingredient = await _get_ingredient_or_404(session, actor, ingredient_id)
    ingredient.activo = False
    await _write_audit(
        session,
        actor,
        accion="ingredient.deactivate",
        entidad_id=ingredient.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return ingredient


async def activate_ingredient(
    session: AsyncSession, actor: AuthContext, ingredient_id: uuid.UUID, ip: str | None = None
) -> Ingredient:
    ingredient = await _get_ingredient_or_404(session, actor, ingredient_id)
    ingredient.activo = True
    await _write_audit(
        session,
        actor,
        accion="ingredient.activate",
        entidad_id=ingredient.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return ingredient
