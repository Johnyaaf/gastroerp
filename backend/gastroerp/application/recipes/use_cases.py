"""
Casos de uso de recetas (10_MODULE_04_SPEC.md §D, §E, §H, Incremento 2).

Sin `company_id` propio en `Recipe` (igual que `ProductVariant`): el
aislamiento se resuelve vía `product_id -> products.company_id`
(`get_product_or_404`, compartido con `application/products/use_cases.py`).

Versionado (§E, principio de precio histórico fijo): `create_recipe` crea
la versión 1 de un producto sin receta vigente todavía. `update_recipe`
("editar") NUNCA muta una versión existente — cierra la vigente
(`vigente_hasta = ahora`, UPDATE condicional `WHERE vigente_hasta IS NULL`,
mismo patrón de concurrencia que `close_cash_session`/`send_to_kitchen` en
`application/cash/use_cases.py`/`application/orders/use_cases.py`) y crea
una versión nueva con los ítems del payload. Si el id recibido ya no es la
versión vigente (porque otro editó primero, o porque directamente es una
versión histórica), el UPDATE condicional afecta 0 filas y se traduce a
`ConflictError` (409) — nunca se sobrescribe una versión ya cerrada.

Gap conocido (a resolver en el Incremento 3, no bloquea este): `ingredients`
es location-scoped (§D3) pero `recipes`/`recipe_items` no llevan
`location_id` — la validación acá solo confirma que el ingrediente
pertenece a la misma empresa, no a un local específico. La resolución de
"qué fila de `ingredients` corresponde a este `recipe_item` en el local de
la orden" queda para la lógica de consumo real de `send_to_kitchen`
(§E.1), fuera de alcance de este incremento.
"""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.products.shared import get_product_or_404
from gastroerp.application.recipes.dto import CreateRecipeInput, RecipeItemInput, UpdateRecipeInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ConflictError, NotFoundError, ValidationError
from gastroerp.domain.ingredients.models import Ingredient
from gastroerp.domain.products.models import Product
from gastroerp.domain.recipes.models import Recipe, RecipeItem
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
            modulo="inventory.recipes",
            entidad="recipe",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _get_recipe_or_404(
    session: AsyncSession, actor: AuthContext, recipe_id: uuid.UUID
) -> Recipe:
    recipe = await session.get(Recipe, recipe_id)
    if recipe is None:
        raise NotFoundError("Receta no encontrada")
    await get_product_or_404(session, actor, recipe.product_id)
    return recipe


async def _validate_items(
    session: AsyncSession, actor: AuthContext, items: list[RecipeItemInput]
) -> None:
    if not items:
        raise ValidationError("La receta debe tener al menos un ingrediente")
    for item in items:
        if item.cantidad <= 0:
            raise ValidationError("La cantidad de cada ingrediente debe ser mayor a 0")
        if item.merma_pct < 0 or item.merma_pct >= 1:
            raise ValidationError("El porcentaje de merma debe estar entre 0 y 1 (exclusivo)")

        ingredient = await session.get(Ingredient, item.ingredient_id)
        if ingredient is None or ingredient.company_id != actor.company_id:
            raise ValidationError("Ingrediente no encontrado")

        unit = await session.get(UnitOfMeasure, item.unit_of_measure_id)
        if unit is None or unit.company_id != actor.company_id:
            raise ValidationError("Unidad de medida no encontrada")


async def _get_vigente_recipe(session: AsyncSession, product_id: uuid.UUID) -> Recipe | None:
    stmt = select(Recipe).where(Recipe.product_id == product_id, Recipe.vigente_hasta.is_(None))
    return (await session.execute(stmt)).scalar_one_or_none()


def _recipe_items_snapshot(items: list[RecipeItemInput]) -> list[dict]:
    return [
        {
            "ingredient_id": str(item.ingredient_id),
            "cantidad": str(item.cantidad),
            "unit_of_measure_id": str(item.unit_of_measure_id),
            "merma_pct": str(item.merma_pct),
            "es_opcional": item.es_opcional,
            "es_descontable": item.es_descontable,
        }
        for item in items
    ]


async def list_recipes(
    session: AsyncSession,
    actor: AuthContext,
    product_id: uuid.UUID | None = None,
    *,
    incluir_historial: bool = False,
    limit: int,
    offset: int,
) -> tuple[list[Recipe], int]:
    filters = [Product.company_id == actor.company_id]
    if product_id is not None:
        filters.append(Recipe.product_id == product_id)
    if not incluir_historial:
        filters.append(Recipe.vigente_hasta.is_(None))

    total = (
        await session.execute(
            select(func.count()).select_from(Recipe).join(Product).where(*filters)
        )
    ).scalar_one()
    stmt = (
        select(Recipe)
        .join(Product)
        .where(*filters)
        .order_by(Recipe.product_id, Recipe.version.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_recipe(session: AsyncSession, actor: AuthContext, recipe_id: uuid.UUID) -> Recipe:
    return await _get_recipe_or_404(session, actor, recipe_id)


async def get_recipe_items(session: AsyncSession, recipe_id: uuid.UUID) -> list[RecipeItem]:
    stmt = select(RecipeItem).where(RecipeItem.recipe_id == recipe_id).order_by(RecipeItem.id)
    return list((await session.execute(stmt)).scalars().all())


async def create_recipe(
    session: AsyncSession, actor: AuthContext, data: CreateRecipeInput, ip: str | None = None
) -> Recipe:
    await get_product_or_404(session, actor, data.product_id)
    if data.rendimiento_porciones < 1:
        raise ValidationError("El rendimiento en porciones debe ser al menos 1")

    existing = await _get_vigente_recipe(session, data.product_id)
    if existing is not None:
        raise ValidationError(
            "Este producto ya tiene una receta vigente. Use PATCH para crear una nueva versión."
        )

    await _validate_items(session, actor, data.items)

    recipe = Recipe(
        id=uuid.uuid4(),
        product_id=data.product_id,
        version=1,
        vigente_hasta=None,
        rendimiento_porciones=data.rendimiento_porciones,
    )
    session.add(recipe)
    await session.flush()

    for item in data.items:
        session.add(
            RecipeItem(
                id=uuid.uuid4(),
                recipe_id=recipe.id,
                ingredient_id=item.ingredient_id,
                cantidad=item.cantidad,
                unit_of_measure_id=item.unit_of_measure_id,
                merma_pct=item.merma_pct,
                es_opcional=item.es_opcional,
                es_descontable=item.es_descontable,
            )
        )
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="recipe.create",
        entidad_id=recipe.id,
        valor_anterior=None,
        valor_nuevo={
            "product_id": str(recipe.product_id),
            "version": recipe.version,
            "rendimiento_porciones": recipe.rendimiento_porciones,
            "items": _recipe_items_snapshot(data.items),
        },
        ip=ip,
    )
    await session.commit()
    return recipe


async def update_recipe(
    session: AsyncSession,
    actor: AuthContext,
    recipe_id: uuid.UUID,
    data: UpdateRecipeInput,
    ip: str | None = None,
) -> Recipe:
    """"Editar" = cerrar la versión vigente + crear la siguiente (§E). `recipe_id`
    debe ser el id de la versión ACTUALMENTE vigente del producto."""
    current = await _get_recipe_or_404(session, actor, recipe_id)
    if data.rendimiento_porciones < 1:
        raise ValidationError("El rendimiento en porciones debe ser al menos 1")
    await _validate_items(session, actor, data.items)

    close_stmt = (
        update(Recipe)
        .where(Recipe.id == current.id, Recipe.vigente_hasta.is_(None))
        .values(vigente_hasta=func.now())
    )
    result = await session.execute(close_stmt)
    if result.rowcount != 1:
        raise ConflictError(
            "Esta versión de la receta ya no está vigente. Consulte la versión "
            "vigente actual del producto y edite esa en su lugar."
        )

    new_recipe = Recipe(
        id=uuid.uuid4(),
        product_id=current.product_id,
        version=current.version + 1,
        vigente_hasta=None,
        rendimiento_porciones=data.rendimiento_porciones,
    )
    session.add(new_recipe)
    await session.flush()

    for item in data.items:
        session.add(
            RecipeItem(
                id=uuid.uuid4(),
                recipe_id=new_recipe.id,
                ingredient_id=item.ingredient_id,
                cantidad=item.cantidad,
                unit_of_measure_id=item.unit_of_measure_id,
                merma_pct=item.merma_pct,
                es_opcional=item.es_opcional,
                es_descontable=item.es_descontable,
            )
        )
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="recipe.new_version",
        entidad_id=new_recipe.id,
        valor_anterior={"closed_recipe_id": str(current.id), "closed_version": current.version},
        valor_nuevo={
            "product_id": str(new_recipe.product_id),
            "version": new_recipe.version,
            "rendimiento_porciones": new_recipe.rendimiento_porciones,
            "items": _recipe_items_snapshot(data.items),
        },
        ip=ip,
    )
    await session.commit()
    return new_recipe
