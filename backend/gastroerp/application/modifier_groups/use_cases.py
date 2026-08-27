"""
Casos de uso de grupos de modificadores y modificadores (04_MODULE_01_SPEC.md §D.9).

Validaciones (aplicadas siempre sobre el estado FINAL resultante, tanto en
creación como en edición parcial):
- `tipo_seleccion` en {"unica", "multiple"}.
- Si `tipo_seleccion == "unica"`, `max_selecciones` debe ser 1.
- `min_selecciones <= max_selecciones`.
- Si `obligatorio`, `min_selecciones >= 1`.
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.modifier_groups.dto import (
    CreateModifierGroupInput,
    CreateModifierInput,
    UpdateModifierGroupInput,
    UpdateModifierInput,
)
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.ingredients.models import Ingredient
from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup

VALID_TIPOS_SELECCION = frozenset({"unica", "multiple"})


async def _write_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    accion: str,
    entidad: str,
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
            modulo="core.modifier_groups",
            entidad=entidad,
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


def _assert_group_rules(
    tipo_seleccion: str, obligatorio: bool, min_selecciones: int, max_selecciones: int
) -> None:
    if tipo_seleccion not in VALID_TIPOS_SELECCION:
        raise ValidationError(
            f"Tipo de selección inválido. Valores permitidos: {sorted(VALID_TIPOS_SELECCION)}"
        )
    if tipo_seleccion == "unica" and max_selecciones != 1:
        raise ValidationError("Un grupo de selección única no puede permitir más de 1 máximo")
    if min_selecciones > max_selecciones:
        raise ValidationError("El mínimo de selecciones no puede ser mayor al máximo")
    if obligatorio and min_selecciones < 1:
        raise ValidationError("Un grupo obligatorio debe exigir al menos 1 selección mínima")


def _group_snapshot(group: ModifierGroup) -> dict:
    return {
        "nombre": group.nombre,
        "tipo_seleccion": group.tipo_seleccion,
        "obligatorio": group.obligatorio,
        "min_selecciones": group.min_selecciones,
        "max_selecciones": group.max_selecciones,
    }


async def _get_group_or_404(
    session: AsyncSession, actor: AuthContext, group_id: uuid.UUID
) -> ModifierGroup:
    group = await session.get(ModifierGroup, group_id)
    if group is None or group.company_id != actor.company_id:
        raise NotFoundError("Grupo de modificadores no encontrado")
    return group


async def list_modifier_groups(
    session: AsyncSession, actor: AuthContext, *, limit: int, offset: int
) -> tuple[list[ModifierGroup], int]:
    base_filter = ModifierGroup.company_id == actor.company_id
    total = (
        await session.execute(select(func.count()).select_from(ModifierGroup).where(base_filter))
    ).scalar_one()
    stmt = (
        select(ModifierGroup)
        .where(base_filter)
        .order_by(ModifierGroup.nombre)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_modifier_group(
    session: AsyncSession, actor: AuthContext, group_id: uuid.UUID
) -> ModifierGroup:
    return await _get_group_or_404(session, actor, group_id)


async def create_modifier_group(
    session: AsyncSession, actor: AuthContext, data: CreateModifierGroupInput, ip: str | None = None
) -> ModifierGroup:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    _assert_group_rules(
        data.tipo_seleccion, data.obligatorio, data.min_selecciones, data.max_selecciones
    )

    group = ModifierGroup(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        nombre=data.nombre,
        tipo_seleccion=data.tipo_seleccion,
        obligatorio=data.obligatorio,
        min_selecciones=data.min_selecciones,
        max_selecciones=data.max_selecciones,
        activo=True,
    )
    session.add(group)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="modifier_group.create",
        entidad="modifier_group",
        entidad_id=group.id,
        valor_anterior=None,
        valor_nuevo=_group_snapshot(group),
        ip=ip,
    )
    await session.commit()
    return group


async def update_modifier_group(
    session: AsyncSession,
    actor: AuthContext,
    group_id: uuid.UUID,
    data: UpdateModifierGroupInput,
    ip: str | None = None,
) -> ModifierGroup:
    group = await _get_group_or_404(session, actor, group_id)
    valor_anterior = _group_snapshot(group)

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        group.nombre = data.nombre
    if data.tipo_seleccion is not None:
        group.tipo_seleccion = data.tipo_seleccion
    if data.obligatorio is not None:
        group.obligatorio = data.obligatorio
    if data.min_selecciones is not None:
        group.min_selecciones = data.min_selecciones
    if data.max_selecciones is not None:
        group.max_selecciones = data.max_selecciones

    _assert_group_rules(
        group.tipo_seleccion, group.obligatorio, group.min_selecciones, group.max_selecciones
    )

    await _write_audit(
        session,
        actor,
        accion="modifier_group.update",
        entidad="modifier_group",
        entidad_id=group.id,
        valor_anterior=valor_anterior,
        valor_nuevo=_group_snapshot(group),
        ip=ip,
    )
    await session.commit()
    return group


async def deactivate_modifier_group(
    session: AsyncSession, actor: AuthContext, group_id: uuid.UUID, ip: str | None = None
) -> ModifierGroup:
    group = await _get_group_or_404(session, actor, group_id)
    group.activo = False
    await _write_audit(
        session,
        actor,
        accion="modifier_group.deactivate",
        entidad="modifier_group",
        entidad_id=group.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return group


async def activate_modifier_group(
    session: AsyncSession, actor: AuthContext, group_id: uuid.UUID, ip: str | None = None
) -> ModifierGroup:
    group = await _get_group_or_404(session, actor, group_id)
    group.activo = True
    await _write_audit(
        session,
        actor,
        accion="modifier_group.activate",
        entidad="modifier_group",
        entidad_id=group.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return group


# --------------------------------------------------------------------------
# Modifiers (dentro de un grupo)
# --------------------------------------------------------------------------


async def list_modifiers(
    session: AsyncSession, actor: AuthContext, group_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[Modifier], int]:
    """Gap cerrado a pedido del Product Owner (Frontend Bloque 5): antes de
    esto no existía forma de leer los modificadores de un grupo — solo
    crearlos/editarlos por ID ya conocido. Bloqueaba la pantalla
    "Modificadores" (expansión por grupo)."""
    await _get_group_or_404(session, actor, group_id)
    base_filter = Modifier.modifier_group_id == group_id
    total = (
        await session.execute(select(func.count()).select_from(Modifier).where(base_filter))
    ).scalar_one()
    stmt = (
        select(Modifier).where(base_filter).order_by(Modifier.nombre).limit(limit).offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


def _modifier_snapshot(modifier: Modifier) -> dict:
    return {
        "nombre": modifier.nombre,
        "precio_adicional": str(modifier.precio_adicional),
        "ingredient_id": str(modifier.ingredient_id) if modifier.ingredient_id else None,
        "cantidad_ingrediente": str(modifier.cantidad_ingrediente)
        if modifier.cantidad_ingrediente is not None
        else None,
    }


async def _validate_ingredient_in_company(
    session: AsyncSession, actor: AuthContext, ingredient_id: uuid.UUID
) -> None:
    """`modifiers.ingredient_id` ahora es una FK real a `ingredients.id`
    (10_MODULE_04_SPEC.md §D, Incremento 2 de Módulo 04) — se valida acá
    antes del INSERT/UPDATE para devolver un 422 legible en vez de dejar
    pasar una `IntegrityError` de violación de FK a un 500 sin manejar,
    mismo criterio que `_validate_unit_of_measure` en
    `application/ingredients/use_cases.py`."""
    ingredient = await session.get(Ingredient, ingredient_id)
    if ingredient is None or ingredient.company_id != actor.company_id:
        raise ValidationError("Ingrediente no encontrado")


async def _get_modifier_or_404(
    session: AsyncSession, actor: AuthContext, group_id: uuid.UUID, modifier_id: uuid.UUID
) -> Modifier:
    await _get_group_or_404(session, actor, group_id)
    modifier = await session.get(Modifier, modifier_id)
    if modifier is None or modifier.modifier_group_id != group_id:
        raise NotFoundError("Modificador no encontrado")
    return modifier


async def create_modifier(
    session: AsyncSession,
    actor: AuthContext,
    group_id: uuid.UUID,
    data: CreateModifierInput,
    ip: str | None = None,
) -> Modifier:
    await _get_group_or_404(session, actor, group_id)

    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    if data.precio_adicional < Decimal("0"):
        raise ValidationError("El precio adicional no puede ser negativo")
    if data.ingredient_id is not None:
        await _validate_ingredient_in_company(session, actor, data.ingredient_id)

    modifier = Modifier(
        id=uuid.uuid4(),
        modifier_group_id=group_id,
        nombre=data.nombre,
        precio_adicional=data.precio_adicional,
        ingredient_id=data.ingredient_id,
        cantidad_ingrediente=data.cantidad_ingrediente,
        activo=True,
    )
    session.add(modifier)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="modifier.create",
        entidad="modifier",
        entidad_id=modifier.id,
        valor_anterior=None,
        valor_nuevo=_modifier_snapshot(modifier),
        ip=ip,
    )
    await session.commit()
    return modifier


async def update_modifier(
    session: AsyncSession,
    actor: AuthContext,
    group_id: uuid.UUID,
    modifier_id: uuid.UUID,
    data: UpdateModifierInput,
    ip: str | None = None,
) -> Modifier:
    modifier = await _get_modifier_or_404(session, actor, group_id, modifier_id)
    valor_anterior = _modifier_snapshot(modifier)

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        modifier.nombre = data.nombre
    if data.precio_adicional is not None:
        if data.precio_adicional < Decimal("0"):
            raise ValidationError("El precio adicional no puede ser negativo")
        modifier.precio_adicional = data.precio_adicional
    if data.ingredient_id_provided:
        if data.ingredient_id is not None:
            await _validate_ingredient_in_company(session, actor, data.ingredient_id)
        modifier.ingredient_id = data.ingredient_id
    if data.cantidad_ingrediente_provided:
        modifier.cantidad_ingrediente = data.cantidad_ingrediente

    await _write_audit(
        session,
        actor,
        accion="modifier.update",
        entidad="modifier",
        entidad_id=modifier.id,
        valor_anterior=valor_anterior,
        valor_nuevo=_modifier_snapshot(modifier),
        ip=ip,
    )
    await session.commit()
    return modifier


async def deactivate_modifier(
    session: AsyncSession,
    actor: AuthContext,
    group_id: uuid.UUID,
    modifier_id: uuid.UUID,
    ip: str | None = None,
) -> Modifier:
    modifier = await _get_modifier_or_404(session, actor, group_id, modifier_id)
    modifier.activo = False
    await _write_audit(
        session,
        actor,
        accion="modifier.deactivate",
        entidad="modifier",
        entidad_id=modifier.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return modifier


async def activate_modifier(
    session: AsyncSession,
    actor: AuthContext,
    group_id: uuid.UUID,
    modifier_id: uuid.UUID,
    ip: str | None = None,
) -> Modifier:
    modifier = await _get_modifier_or_404(session, actor, group_id, modifier_id)
    modifier.activo = True
    await _write_audit(
        session,
        actor,
        accion="modifier.activate",
        entidad="modifier",
        entidad_id=modifier.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return modifier
