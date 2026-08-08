"""
Casos de uso de asociación producto↔grupo de modificadores
(03_DATABASE.md §3, flujo "Crear producto" de 04_MODULE_01_SPEC.md §E).

No hay una pantalla dedicada en la spec para esta asociación — el flujo de
usuario la ubica como un paso dentro de la pantalla de Producto ("(Opcional)
Asociar grupos de modificadores"), así que vive aquí y usa el mismo permiso
`products.manage` (decisión documentada en la entrega).
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.products.shared import get_product_or_404, write_product_audit
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.modifier_groups.models import ModifierGroup
from gastroerp.domain.products.models import ProductModifier, ProductVariant


async def _assert_modifier_group_in_company(
    session: AsyncSession, actor: AuthContext, modifier_group_id: uuid.UUID
) -> ModifierGroup:
    group = await session.get(ModifierGroup, modifier_group_id)
    if group is None or group.company_id != actor.company_id:
        raise NotFoundError("Grupo de modificadores no encontrado")
    return group


async def _assert_variant_of_product(
    session: AsyncSession, product_id: uuid.UUID, variant_id: uuid.UUID
) -> None:
    variant = await session.get(ProductVariant, variant_id)
    if variant is None or variant.product_id != product_id:
        raise NotFoundError("Variante no encontrada")


async def list_product_modifiers(
    session: AsyncSession, actor: AuthContext, product_id: uuid.UUID
) -> list[ProductModifier]:
    await get_product_or_404(session, actor, product_id)
    stmt = select(ProductModifier).where(ProductModifier.product_id == product_id)
    return list((await session.execute(stmt)).scalars().all())


async def attach_modifier_group(
    session: AsyncSession,
    actor: AuthContext,
    product_id: uuid.UUID,
    modifier_group_id: uuid.UUID,
    product_variant_id: uuid.UUID | None = None,
    ip: str | None = None,
) -> ProductModifier:
    await get_product_or_404(session, actor, product_id)
    await _assert_modifier_group_in_company(session, actor, modifier_group_id)
    if product_variant_id is not None:
        await _assert_variant_of_product(session, product_id, product_variant_id)

    duplicate_stmt = select(ProductModifier).where(
        ProductModifier.product_id == product_id,
        ProductModifier.modifier_group_id == modifier_group_id,
        ProductModifier.product_variant_id == product_variant_id,
    )
    existing = (await session.execute(duplicate_stmt)).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("Este grupo de modificadores ya está asociado")

    association = ProductModifier(
        id=uuid.uuid4(),
        product_id=product_id,
        product_variant_id=product_variant_id,
        modifier_group_id=modifier_group_id,
    )
    session.add(association)
    await session.flush()

    await write_product_audit(
        session,
        actor,
        accion="product_modifier.attach",
        entidad="product_modifier",
        entidad_id=association.id,
        valor_anterior=None,
        valor_nuevo={
            "product_id": str(product_id),
            "product_variant_id": str(product_variant_id) if product_variant_id else None,
            "modifier_group_id": str(modifier_group_id),
        },
        ip=ip,
    )
    await session.commit()
    return association


async def detach_modifier_group(
    session: AsyncSession,
    actor: AuthContext,
    product_id: uuid.UUID,
    association_id: uuid.UUID,
    ip: str | None = None,
) -> None:
    await get_product_or_404(session, actor, product_id)
    association = await session.get(ProductModifier, association_id)
    if association is None or association.product_id != product_id:
        raise NotFoundError("Asociación no encontrada")

    valor_anterior = {
        "product_id": str(association.product_id),
        "product_variant_id": str(association.product_variant_id)
        if association.product_variant_id
        else None,
        "modifier_group_id": str(association.modifier_group_id),
    }
    await session.delete(association)

    await write_product_audit(
        session,
        actor,
        accion="product_modifier.detach",
        entidad="product_modifier",
        entidad_id=association_id,
        valor_anterior=valor_anterior,
        valor_nuevo=None,
        ip=ip,
    )
    await session.commit()
