"""
Casos de uso de variantes de producto (04_MODULE_01_SPEC.md §D.8).

`Eliminar variante` es DELETE físico. La regla condicional de la spec
("solo si no tiene ventas históricas asociadas") la garantiza hoy la FK real
`fk_order_items_product_variant_id` (`ON DELETE` por default de Postgres,
NO ACTION — verificado contra `gastroerp_test`), no una verificación previa
en este módulo: `delete_variant` intenta el DELETE físico igual y traduce la
violación de esa FK específica a un `ConflictError` legible (fix puntual,
no Módulo 03 — Recetas/Historial de ventas, que eventualmente podría
reemplazar esto por soft-delete real).

D.8 no trae una línea "Auditoría:" explícita como el resto de las pantallas,
pero se audita igual por consistencia con la regla general de
01_PRODUCT_REQUIREMENTS.md §6 ("acciones sensibles siempre quedan auditadas") —
crear/editar/eliminar una variante afecta precio y catálogo de venta.

`recipe_id` (10_MODULE_04_SPEC.md v1.5 §K.4, Incremento 4 de Módulo 04):
override opcional de receta por variante — `send_to_kitchen`
(`application/orders/use_cases.py::_resolve_recipe_for_item`) lo usa en
vez de la receta vigente del producto cuando está seteado (§E.1). Solo se
edita vía `update_variant` (`products.manage`, sin permiso nuevo); no forma
parte de `create_variant` (no fue pedido, y una variante recién creada no
tiene por qué ya tener un override — se asigna después).
"""

import uuid
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.products.dto import (
    CreateProductVariantInput,
    UpdateProductVariantInput,
)
from gastroerp.application.products.shared import (
    assert_kitchen_station_in_company,
    get_product_or_404,
    write_product_audit,
)
from gastroerp.domain.errors import ConflictError, NotFoundError, ValidationError
from gastroerp.domain.products.models import ProductVariant
from gastroerp.domain.recipes.models import Recipe

_VARIANT_IN_USE_FK = "fk_order_items_product_variant_id"
# 23503 = foreign_key_violation (clase 23, Integrity Constraint Violation) —
# código SQLSTATE de Postgres, estable sin importar el idioma del server
# (a diferencia del texto del mensaje, que sí se traduce; asyncpg además
# reconstruye el objeto de excepción al cruzar el driver y no conserva el
# atributo `constraint_name` del error original — el nombre de la
# constraint sigue apareciendo literal dentro del mensaje, eso sí es
# confiable, verificado contra el mensaje real de Postgres).
_FOREIGN_KEY_VIOLATION_SQLSTATE = "23503"


async def _assert_unique_variant_name(
    session: AsyncSession, product_id: uuid.UUID, nombre: str, exclude_id: uuid.UUID | None
) -> None:
    stmt = select(ProductVariant).where(
        ProductVariant.product_id == product_id, ProductVariant.nombre == nombre
    )
    if exclude_id is not None:
        stmt = stmt.where(ProductVariant.id != exclude_id)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("Ya existe una variante con ese nombre en este producto")


async def _get_variant_or_404(
    session: AsyncSession, actor: AuthContext, product_id: uuid.UUID, variant_id: uuid.UUID
) -> ProductVariant:
    await get_product_or_404(session, actor, product_id)
    variant = await session.get(ProductVariant, variant_id)
    if variant is None or variant.product_id != product_id:
        raise NotFoundError("Variante no encontrada")
    return variant


async def _assert_recipe_belongs_to_product(
    session: AsyncSession, recipe_id: uuid.UUID, product_id: uuid.UUID
) -> None:
    """No se puede asignar a una variante la receta de un producto distinto
    (10_MODULE_04_SPEC.md v1.5 §K.4, validación explícitamente pedida)."""
    recipe = await session.get(Recipe, recipe_id)
    if recipe is None or recipe.product_id != product_id:
        raise ValidationError("La receta no pertenece a este producto")


def _snapshot(variant: ProductVariant) -> dict:
    return {
        "nombre": variant.nombre,
        "precio_venta_override": str(variant.precio_venta_override)
        if variant.precio_venta_override is not None
        else None,
        "sku": variant.sku,
        "recipe_id": str(variant.recipe_id) if variant.recipe_id is not None else None,
    }


async def list_variants(
    session: AsyncSession, actor: AuthContext, product_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[ProductVariant], int]:
    await get_product_or_404(session, actor, product_id)
    base_filter = ProductVariant.product_id == product_id
    total = (
        await session.execute(select(func.count()).select_from(ProductVariant).where(base_filter))
    ).scalar_one()
    stmt = (
        select(ProductVariant)
        .where(base_filter)
        .order_by(ProductVariant.nombre)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def create_variant(
    session: AsyncSession,
    actor: AuthContext,
    product_id: uuid.UUID,
    data: CreateProductVariantInput,
    ip: str | None = None,
) -> ProductVariant:
    await get_product_or_404(session, actor, product_id)

    if not data.nombre.strip():
        raise ValidationError("El nombre de la variante es obligatorio")
    await _assert_unique_variant_name(session, product_id, data.nombre, exclude_id=None)

    if data.precio_venta_override is not None and data.precio_venta_override <= Decimal("0"):
        raise ValidationError("El precio debe ser mayor a 0")

    if data.kitchen_station_id is not None:
        await assert_kitchen_station_in_company(session, actor, data.kitchen_station_id)

    variant = ProductVariant(
        id=uuid.uuid4(),
        product_id=product_id,
        nombre=data.nombre,
        precio_venta_override=data.precio_venta_override,
        sku=data.sku,
        kitchen_station_id=data.kitchen_station_id,
        activo=True,
    )
    session.add(variant)
    await session.flush()

    await write_product_audit(
        session,
        actor,
        accion="product_variant.create",
        entidad="product_variant",
        entidad_id=variant.id,
        valor_anterior=None,
        valor_nuevo=_snapshot(variant),
        ip=ip,
    )
    await session.commit()
    return variant


async def update_variant(
    session: AsyncSession,
    actor: AuthContext,
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    data: UpdateProductVariantInput,
    ip: str | None = None,
) -> ProductVariant:
    variant = await _get_variant_or_404(session, actor, product_id, variant_id)
    valor_anterior = _snapshot(variant)

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre de la variante es obligatorio")
        await _assert_unique_variant_name(session, product_id, data.nombre, exclude_id=variant.id)
        variant.nombre = data.nombre

    if data.precio_venta_override_provided:
        if data.precio_venta_override is not None and data.precio_venta_override <= Decimal("0"):
            raise ValidationError("El precio debe ser mayor a 0")
        variant.precio_venta_override = data.precio_venta_override

    if data.sku is not None:
        variant.sku = data.sku

    if data.kitchen_station_id_provided:
        if data.kitchen_station_id is not None:
            await assert_kitchen_station_in_company(session, actor, data.kitchen_station_id)
        variant.kitchen_station_id = data.kitchen_station_id

    if data.recipe_id_provided:
        if data.recipe_id is not None:
            await _assert_recipe_belongs_to_product(session, data.recipe_id, product_id)
        variant.recipe_id = data.recipe_id

    await write_product_audit(
        session,
        actor,
        accion="product_variant.update",
        entidad="product_variant",
        entidad_id=variant.id,
        valor_anterior=valor_anterior,
        valor_nuevo=_snapshot(variant),
        ip=ip,
    )
    await session.commit()
    return variant


async def delete_variant(
    session: AsyncSession,
    actor: AuthContext,
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    ip: str | None = None,
) -> None:
    variant = await _get_variant_or_404(session, actor, product_id, variant_id)
    valor_anterior = _snapshot(variant)

    try:
        await session.execute(delete(ProductVariant).where(ProductVariant.id == variant.id))
    except IntegrityError as exc:
        await session.rollback()
        if getattr(exc.orig, "sqlstate", None) == _FOREIGN_KEY_VIOLATION_SQLSTATE and _VARIANT_IN_USE_FK in str(
            exc.orig
        ):
            raise ConflictError(
                "No se puede eliminar la variante: tiene ventas asociadas. "
                "Desactívela en su lugar."
            ) from exc
        raise

    await write_product_audit(
        session,
        actor,
        accion="product_variant.delete",
        entidad="product_variant",
        entidad_id=variant_id,
        valor_anterior=valor_anterior,
        valor_nuevo=None,
        ip=ip,
    )
    await session.commit()
