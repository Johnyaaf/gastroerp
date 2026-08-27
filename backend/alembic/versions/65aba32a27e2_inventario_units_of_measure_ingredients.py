"""inventario: units_of_measure, ingredients

Revision ID: 65aba32a27e2
Revises: be1c08e69988
Create Date: 2026-08-27

Incremento 1 del Módulo 04 (10_MODULE_04_SPEC.md §D, §F): `units_of_measure`
(company-scoped) + `ingredients` (company_id + location_id explícitos,
mismo patrón estructural que `cash_registers`). Sin `recipes`/
`recipe_items`/`inventory_movements`/`inventory_counts` todavía (§K,
Incrementos 2/3) — ninguna FK real se agrega a `product_variants.recipe_id`
/`modifiers.ingredient_id`/`order_items.recipe_id` en este incremento
(siguen siendo UUID simples sin constraint, eso es Incremento 2).

Sincronización de permisos (02_ARCHITECTURE.md §3, mismo patrón que
`2531fba1f0b5`/`f9ce80347820`): inserta los 9 códigos nuevos de §F en el
catálogo global `permissions` y otorga cada uno al rol ADMIN de TODA
empresa ya existente. Los presets de GERENTE/CAJERO/GARZÓN/COCINA/BODEGA
para empresas ya existentes no se sincronizan aquí (la arquitectura solo
exige ADMIN); re-ejecutar `scripts/seed_rbac.py` para esa empresa si hace
falta, o ajustar vía `PATCH /roles/{id}/permissions`.
"""

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

revision = "65aba32a27e2"
down_revision = "be1c08e69988"
branch_labels = None
depends_on = None


NEW_PERMISSIONS = (
    ("ingredients.view", "inventory.ingredients", "Ver ingredientes de un local"),
    ("ingredients.manage", "inventory.ingredients", "Crear, editar y desactivar ingredientes"),
    ("units_of_measure.view", "inventory.units_of_measure", "Ver unidades de medida"),
    (
        "units_of_measure.manage",
        "inventory.units_of_measure",
        "Crear, editar y desactivar unidades de medida",
    ),
    ("recipes.view", "inventory.recipes", "Ver recetas de productos"),
    ("recipes.manage", "inventory.recipes", "Crear nuevas versiones de recetas"),
    ("inventory.view", "inventory.movements", "Ver movimientos de inventario"),
    (
        "inventory.adjust",
        "inventory.movements",
        "Registrar ajustes manuales de stock (acción sensible)",
    ),
    ("inventory_counts.manage", "inventory.counts", "Registrar conteos físicos de inventario"),
)


def upgrade() -> None:
    # --- units_of_measure ------------------------------------------------
    op.create_table(
        "units_of_measure",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=50), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name="fk_units_of_measure_company_id"
        ),
    )
    op.create_index(
        "ix_units_of_measure_company_id", "units_of_measure", ["company_id"], unique=False
    )

    # --- ingredients -------------------------------------------------------
    op.create_table(
        "ingredients",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("unit_of_measure_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stock_actual", sa.Numeric(12, 4), nullable=False, server_default="0"),
        sa.Column(
            "costo_promedio_ponderado", sa.Numeric(12, 4), nullable=False, server_default="0"
        ),
        sa.Column("stock_minimo", sa.Numeric(12, 4), nullable=False, server_default="0"),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_ingredients_company_id"),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_ingredients_location_id"
        ),
        sa.ForeignKeyConstraint(
            ["unit_of_measure_id"],
            ["units_of_measure.id"],
            name="fk_ingredients_unit_of_measure_id",
        ),
    )
    op.create_index("ix_ingredients_company_id", "ingredients", ["company_id"], unique=False)
    op.create_index("ix_ingredients_location_id", "ingredients", ["location_id"], unique=False)
    op.create_index(
        "ix_ingredients_unit_of_measure_id", "ingredients", ["unit_of_measure_id"], unique=False
    )

    # --- catálogo de permisos + ADMIN de empresas existentes --------------
    connection = op.get_bind()

    permissions_table = sa.table(
        "permissions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
        sa.column("modulo", sa.String),
        sa.column("descripcion", sa.String),
    )
    roles_table = sa.table(
        "roles",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
    )
    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("role_id", postgresql.UUID(as_uuid=True)),
        sa.column("permission_id", postgresql.UUID(as_uuid=True)),
    )

    permission_ids: dict[str, uuid.UUID] = {}
    for code, modulo, descripcion in NEW_PERMISSIONS:
        permission_id = uuid.uuid4()
        stmt = (
            pg_insert(permissions_table)
            .values(id=permission_id, code=code, modulo=modulo, descripcion=descripcion)
            .on_conflict_do_nothing(index_elements=["code"])
            .returning(permissions_table.c.id)
        )
        result = connection.execute(stmt).scalar_one_or_none()
        if result is None:
            result = connection.execute(
                sa.select(permissions_table.c.id).where(permissions_table.c.code == code)
            ).scalar_one()
        permission_ids[code] = result

    admin_role_ids = connection.execute(
        sa.select(roles_table.c.id).where(roles_table.c.code == "ADMIN")
    ).scalars().all()

    for role_id in admin_role_ids:
        for permission_id in permission_ids.values():
            stmt = (
                pg_insert(role_permissions_table)
                .values(id=uuid.uuid4(), role_id=role_id, permission_id=permission_id)
                .on_conflict_do_nothing(index_elements=["role_id", "permission_id"])
            )
            connection.execute(stmt)


def downgrade() -> None:
    op.drop_index("ix_ingredients_unit_of_measure_id", table_name="ingredients")
    op.drop_index("ix_ingredients_location_id", table_name="ingredients")
    op.drop_index("ix_ingredients_company_id", table_name="ingredients")
    op.drop_table("ingredients")
    op.drop_index("ix_units_of_measure_company_id", table_name="units_of_measure")
    op.drop_table("units_of_measure")
    # No revierte los permisos/role_permissions sembrados (mismo criterio
    # que el resto de catálogos del sistema).
