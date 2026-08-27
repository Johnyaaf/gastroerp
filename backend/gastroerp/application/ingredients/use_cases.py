"""
Casos de uso de ingredientes (10_MODULE_04_SPEC.md §D, §H). Location-scoped
con `company_id`+`location_id` explícitos — mismo patrón estructural que
`application/cash/use_cases.py` para `CashRegister` (empresa distinta ->
404, misma empresa fuera de `user_locations` -> 403, ADMIN sin restricción).

`stock_actual`/`costo_promedio_ponderado` NO son parte de este CRUD (ver
docstring de `domain/ingredients/models.py`) — nacen en 0 y se quedan en 0
hasta que exista el mecanismo real de movimientos de inventario (§K,
Incremento 3). `stock_minimo` sí es editable: es un umbral de alerta, no un
saldo derivado.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.ingredients.dto import CreateIngredientInput, UpdateIngredientInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.ingredients.models import Ingredient
from gastroerp.domain.locations.models import Location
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


async def _get_location_in_scope(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID
) -> Location:
    """Empresa distinta -> 404. Misma empresa pero fuera de `user_locations`
    -> 403. ADMIN sin restricción — mismo criterio ya usado en
    `application/tables/use_cases.py::_assert_location_in_company` y
    `application/cash/shared.py::get_location_in_scope` (duplicación
    deliberada entre módulos, patrón ya establecido)."""
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    if not actor.can_access_location(location.id):
        raise ForbiddenError("No tiene acceso a este local")
    return location


async def _get_ingredient_or_404(
    session: AsyncSession, actor: AuthContext, ingredient_id: uuid.UUID
) -> Ingredient:
    ingredient = await session.get(Ingredient, ingredient_id)
    if ingredient is None or ingredient.company_id != actor.company_id:
        raise NotFoundError("Ingrediente no encontrado")
    if not actor.can_access_location(ingredient.location_id):
        raise ForbiddenError("No tiene acceso a este local")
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
    location_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Ingredient], int]:
    filters = [Ingredient.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(Ingredient.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(Ingredient.location_id == location_id)

    total = (
        await session.execute(select(func.count()).select_from(Ingredient).where(*filters))
    ).scalar_one()
    stmt = (
        select(Ingredient).where(*filters).order_by(Ingredient.nombre).limit(limit).offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_ingredient(
    session: AsyncSession, actor: AuthContext, ingredient_id: uuid.UUID
) -> Ingredient:
    return await _get_ingredient_or_404(session, actor, ingredient_id)


async def create_ingredient(
    session: AsyncSession, actor: AuthContext, data: CreateIngredientInput, ip: str | None = None
) -> Ingredient:
    location = await _get_location_in_scope(session, actor, data.location_id)
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    await _validate_unit_of_measure(session, actor, data.unit_of_measure_id)
    if data.stock_minimo < 0:
        raise ValidationError("El stock mínimo no puede ser negativo")

    ingredient = Ingredient(
        id=uuid.uuid4(),
        company_id=location.company_id,
        location_id=location.id,
        nombre=data.nombre,
        unit_of_measure_id=data.unit_of_measure_id,
        stock_actual=0,
        costo_promedio_ponderado=0,
        stock_minimo=data.stock_minimo,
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
        valor_nuevo={"nombre": ingredient.nombre, "location_id": str(location.id)},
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
    valor_anterior = {"nombre": ingredient.nombre, "stock_minimo": str(ingredient.stock_minimo)}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        ingredient.nombre = data.nombre
    if data.unit_of_measure_id is not None:
        await _validate_unit_of_measure(session, actor, data.unit_of_measure_id)
        ingredient.unit_of_measure_id = data.unit_of_measure_id
    if data.stock_minimo is not None:
        if data.stock_minimo < 0:
            raise ValidationError("El stock mínimo no puede ser negativo")
        ingredient.stock_minimo = data.stock_minimo

    valor_nuevo = {"nombre": ingredient.nombre, "stock_minimo": str(ingredient.stock_minimo)}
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
