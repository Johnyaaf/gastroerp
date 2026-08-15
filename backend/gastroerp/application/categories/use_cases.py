"""
Casos de uso de categorías (04_MODULE_01_SPEC.md §D.6, §F, §K, §M.3).

Reglas de negocio:
- Sin ciclos: una categoría no puede ser su propio ancestro, directo ni
  indirecto (no expresable como CHECK de PostgreSQL).
- Desactivar una categoría con subcategorías activas se BLOQUEA, sin
  cascada (decisión CERRADA, 04_MODULE_01_SPEC.md §M.3).
- Desactivar una categoría con productos activos asociados también se
  BLOQUEA (§D.6). Esta verificación quedó diferida en el Incremento 2
  (Productos no existía todavía) y se completa aquí en el Incremento 3.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.categories.dto import CreateCategoryInput, UpdateCategoryInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.categories.models import Category
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.products.models import Product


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
            modulo="core.categories",
            entidad="category",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _get_category_or_404(
    session: AsyncSession, actor: AuthContext, category_id: uuid.UUID
) -> Category:
    category = await session.get(Category, category_id)
    if category is None or category.company_id != actor.company_id:
        raise NotFoundError("Categoría no encontrada")
    return category


async def _assert_parent_valid(
    session: AsyncSession,
    actor: AuthContext,
    parent_id: uuid.UUID,
    *,
    category_id: uuid.UUID | None,
) -> None:
    parent = await session.get(Category, parent_id)
    if parent is None or parent.company_id != actor.company_id:
        raise NotFoundError("Categoría padre no encontrada")

    if category_id is None:
        return

    if parent_id == category_id:
        raise ValidationError("Una categoría no puede ser su propio ancestro")

    current_id: uuid.UUID | None = parent_id
    visited: set[uuid.UUID] = set()
    while current_id is not None:
        if current_id in visited:
            break
        visited.add(current_id)
        if current_id == category_id:
            raise ValidationError("Una categoría no puede ser su propio ancestro")
        ancestor = await session.get(Category, current_id)
        current_id = ancestor.parent_id if ancestor is not None else None


async def list_categories(
    session: AsyncSession, actor: AuthContext, *, limit: int, offset: int
) -> tuple[list[Category], int]:
    base_filter = Category.company_id == actor.company_id
    total = (
        await session.execute(select(func.count()).select_from(Category).where(base_filter))
    ).scalar_one()
    stmt = (
        select(Category).where(base_filter).order_by(Category.nombre).limit(limit).offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_category(session: AsyncSession, actor: AuthContext, category_id: uuid.UUID) -> Category:
    return await _get_category_or_404(session, actor, category_id)


async def create_category(
    session: AsyncSession, actor: AuthContext, data: CreateCategoryInput, ip: str | None = None
) -> Category:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")

    if data.parent_id is not None:
        await _assert_parent_valid(session, actor, data.parent_id, category_id=None)

    category = Category(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        parent_id=data.parent_id,
        nombre=data.nombre,
        orden=data.orden,
        activo=True,
    )
    session.add(category)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="category.create",
        entidad_id=category.id,
        valor_anterior=None,
        valor_nuevo={"nombre": category.nombre, "parent_id": str(category.parent_id) if category.parent_id else None},
        ip=ip,
    )
    await session.commit()
    return category


async def update_category(
    session: AsyncSession,
    actor: AuthContext,
    category_id: uuid.UUID,
    data: UpdateCategoryInput,
    ip: str | None = None,
) -> Category:
    category = await _get_category_or_404(session, actor, category_id)
    valor_anterior = {"nombre": category.nombre, "parent_id": str(category.parent_id) if category.parent_id else None}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        category.nombre = data.nombre

    if data.parent_id_provided:
        if data.parent_id is not None:
            await _assert_parent_valid(session, actor, data.parent_id, category_id=category.id)
        category.parent_id = data.parent_id

    if data.orden is not None:
        category.orden = data.orden

    valor_nuevo = {"nombre": category.nombre, "parent_id": str(category.parent_id) if category.parent_id else None}
    await _write_audit(
        session,
        actor,
        accion="category.update",
        entidad_id=category.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return category


async def deactivate_category(
    session: AsyncSession, actor: AuthContext, category_id: uuid.UUID, ip: str | None = None
) -> Category:
    category = await _get_category_or_404(session, actor, category_id)

    active_children_stmt = select(func.count()).select_from(Category).where(
        Category.parent_id == category.id, Category.activo.is_(True)
    )
    active_children = (await session.execute(active_children_stmt)).scalar_one()
    if active_children > 0:
        raise ValidationError(
            "Esta categoría tiene subcategorías activas, reubíquelas o desactívelas antes"
        )

    # Completa la verificación que quedó diferida en el Incremento 2 (ahora
    # que products existe, 04_MODULE_01_SPEC.md §D.6 exige bloquear la
    # desactivación si hay productos activos asociados).
    active_products_stmt = select(func.count()).select_from(Product).where(
        Product.category_id == category.id, Product.activo.is_(True)
    )
    active_products = (await session.execute(active_products_stmt)).scalar_one()
    if active_products > 0:
        raise ValidationError(
            "Esta categoría tiene productos activos, reubíquelos antes de desactivarla"
        )

    category.activo = False
    await _write_audit(
        session,
        actor,
        accion="category.deactivate",
        entidad_id=category.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return category


async def activate_category(
    session: AsyncSession, actor: AuthContext, category_id: uuid.UUID, ip: str | None = None
) -> Category:
    category = await _get_category_or_404(session, actor, category_id)
    category.activo = True
    await _write_audit(
        session,
        actor,
        accion="category.activate",
        entidad_id=category.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return category
