"""
Casos de uso de productos (04_MODULE_01_SPEC.md §D.7, §F, §K).

Reglas:
- SKU único por empresa; precio > 0; categoría obligatoria y de la misma
  empresa; estación de cocina obligatoria si `requiere_preparacion=True`.
- `activo` (catálogo) y `disponible` (operativo) son campos independientes.
  Solo se audita la creación, ediciones y activar/desactivar — NO el toggle
  de disponibilidad (04_MODULE_01_SPEC.md §J: alta frecuencia, sin ruido).
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.products.dto import CreateProductInput, UpdateProductInput
from gastroerp.application.products.shared import (
    assert_kitchen_station_in_company,
    get_product_or_404,
    write_product_audit,
)
from gastroerp.domain.categories.models import Category
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.products.models import Product


async def _assert_category_in_company(
    session: AsyncSession, actor: AuthContext, category_id: uuid.UUID
) -> Category:
    category = await session.get(Category, category_id)
    if category is None or category.company_id != actor.company_id:
        raise NotFoundError("Categoría no encontrada")
    return category


async def _assert_unique_sku(
    session: AsyncSession, actor: AuthContext, sku: str, exclude_id: uuid.UUID | None
) -> None:
    stmt = select(Product).where(Product.company_id == actor.company_id, Product.sku == sku)
    if exclude_id is not None:
        stmt = stmt.where(Product.id != exclude_id)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("El SKU ya existe")


def _snapshot(product: Product) -> dict:
    return {
        "nombre": product.nombre,
        "sku": product.sku,
        "category_id": str(product.category_id),
        "precio_venta": str(product.precio_venta),
        "kitchen_station_id": str(product.kitchen_station_id) if product.kitchen_station_id else None,
        "requiere_preparacion": product.requiere_preparacion,
        "tiene_receta": product.tiene_receta,
    }


async def list_products(
    session: AsyncSession,
    actor: AuthContext,
    category_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Product], int]:
    filters = [Product.company_id == actor.company_id]
    if category_id is not None:
        filters.append(Product.category_id == category_id)

    total = (
        await session.execute(select(func.count()).select_from(Product).where(*filters))
    ).scalar_one()
    stmt = select(Product).where(*filters).order_by(Product.nombre).limit(limit).offset(offset)
    return list((await session.execute(stmt)).scalars().all()), total


async def get_product(session: AsyncSession, actor: AuthContext, product_id: uuid.UUID) -> Product:
    return await get_product_or_404(session, actor, product_id)


async def create_product(
    session: AsyncSession, actor: AuthContext, data: CreateProductInput, ip: str | None = None
) -> Product:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    if not data.sku.strip():
        raise ValidationError("El SKU es obligatorio")
    if data.precio_venta <= Decimal("0"):
        raise ValidationError("El precio debe ser mayor a 0")

    await _assert_category_in_company(session, actor, data.category_id)
    await _assert_unique_sku(session, actor, data.sku, exclude_id=None)

    if data.requiere_preparacion and data.kitchen_station_id is None:
        raise ValidationError(
            "Debe seleccionar una estación de cocina, o marcar el producto como "
            "'no requiere preparación'"
        )
    if data.kitchen_station_id is not None:
        await assert_kitchen_station_in_company(session, actor, data.kitchen_station_id)

    product = Product(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        category_id=data.category_id,
        kitchen_station_id=data.kitchen_station_id,
        nombre=data.nombre,
        sku=data.sku,
        precio_venta=data.precio_venta,
        tiene_receta=data.tiene_receta,
        requiere_preparacion=data.requiere_preparacion,
        activo=True,
        disponible=True,
    )
    session.add(product)
    await session.flush()

    await write_product_audit(
        session,
        actor,
        accion="product.create",
        entidad_id=product.id,
        valor_anterior=None,
        valor_nuevo=_snapshot(product),
        ip=ip,
    )
    await session.commit()
    return product


async def update_product(
    session: AsyncSession,
    actor: AuthContext,
    product_id: uuid.UUID,
    data: UpdateProductInput,
    ip: str | None = None,
) -> Product:
    product = await get_product_or_404(session, actor, product_id)
    valor_anterior = _snapshot(product)

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        product.nombre = data.nombre

    if data.sku is not None:
        if not data.sku.strip():
            raise ValidationError("El SKU es obligatorio")
        await _assert_unique_sku(session, actor, data.sku, exclude_id=product.id)
        product.sku = data.sku

    if data.category_id is not None:
        await _assert_category_in_company(session, actor, data.category_id)
        product.category_id = data.category_id

    if data.precio_venta is not None:
        if data.precio_venta <= Decimal("0"):
            raise ValidationError("El precio debe ser mayor a 0")
        product.precio_venta = data.precio_venta

    if data.requiere_preparacion is not None:
        product.requiere_preparacion = data.requiere_preparacion

    if data.kitchen_station_id_provided:
        if data.kitchen_station_id is not None:
            await assert_kitchen_station_in_company(session, actor, data.kitchen_station_id)
        product.kitchen_station_id = data.kitchen_station_id

    if data.tiene_receta is not None:
        product.tiene_receta = data.tiene_receta

    if product.requiere_preparacion and product.kitchen_station_id is None:
        raise ValidationError(
            "Debe seleccionar una estación de cocina, o marcar el producto como "
            "'no requiere preparación'"
        )

    await write_product_audit(
        session,
        actor,
        accion="product.update",
        entidad_id=product.id,
        valor_anterior=valor_anterior,
        valor_nuevo=_snapshot(product),
        ip=ip,
    )
    await session.commit()
    return product


async def activate_product(
    session: AsyncSession, actor: AuthContext, product_id: uuid.UUID, ip: str | None = None
) -> Product:
    product = await get_product_or_404(session, actor, product_id)
    product.activo = True
    await write_product_audit(
        session,
        actor,
        accion="product.activate",
        entidad_id=product.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return product


async def deactivate_product(
    session: AsyncSession, actor: AuthContext, product_id: uuid.UUID, ip: str | None = None
) -> Product:
    product = await get_product_or_404(session, actor, product_id)
    product.activo = False
    await write_product_audit(
        session,
        actor,
        accion="product.deactivate",
        entidad_id=product.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return product


async def toggle_availability(
    session: AsyncSession, actor: AuthContext, product_id: uuid.UUID
) -> Product:
    """Sin auditoría (04_MODULE_01_SPEC.md §J): acción operativa de alta frecuencia."""
    product = await get_product_or_404(session, actor, product_id)
    product.disponible = not product.disponible
    await session.commit()
    return product
