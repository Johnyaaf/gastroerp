"""recipes, recipe_items + FKs reales a product_variants/modifiers/order_items

Revision ID: cacd4a36ee74
Revises: 65aba32a27e2
Create Date: 2026-08-27

Incremento 2 del Módulo 04 (10_MODULE_04_SPEC.md v1.2 §D, §F): `recipes`
(versionada: `version`, `vigente_desde`, `vigente_hasta`,
`rendimiento_porciones`) + `recipe_items` (`cantidad`, `unit_of_measure_id`,
`merma_pct`, `es_opcional`, `es_descontable`). Sin `company_id` propio en
`recipes` (igual que `product_variants`): el aislamiento se resuelve vía
`product_id -> products.company_id`.

Agrega los ForeignKeyConstraint reales a las 3 columnas que hasta ahora eran
UUID simples sin constraint: `product_variants.recipe_id`,
`modifiers.ingredient_id`, `order_items.recipe_id` — ahora que `recipes` e
`ingredients` existen como tablas reales. Ninguna de las 3 tenía índice
antes (no se usaban en ningún filtro real todavía); se agrega uno por cada
columna, igual que el resto de las FK del esquema.

Sin cambios de datos: los 9 permisos de §F (incluidos `recipes.view`/
`.manage`) ya fueron sembrados en `65aba32a27e2` (Incremento 1). El cierre
del preset de rol para `recipes.*` (GERENTE/BODEGA manage,
CAJERO/GARZÓN/COCINA view) es una decisión que vive en
`domain/permissions/catalog.py` y se aplica vía
`seed_company_roles_and_permissions` para cada empresa — no se backfillea a
empresas ya existentes (mismo criterio ya documentado en `65aba32a27e2`).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "cacd4a36ee74"
down_revision = "65aba32a27e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- recipes -----------------------------------------------------------
    op.create_table(
        "recipes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "vigente_desde",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("vigente_hasta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rendimiento_porciones", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_recipes_product_id"),
        sa.UniqueConstraint("product_id", "version", name="uq_recipes_product_version"),
    )
    op.create_index("ix_recipes_product_id", "recipes", ["product_id"], unique=False)
    op.create_index(
        "uq_recipes_product_vigente",
        "recipes",
        ["product_id"],
        unique=True,
        postgresql_where=sa.text("vigente_hasta IS NULL"),
    )

    # --- recipe_items --------------------------------------------------------
    op.create_table(
        "recipe_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cantidad", sa.Numeric(12, 4), nullable=False),
        sa.Column("unit_of_measure_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("merma_pct", sa.Numeric(5, 4), nullable=False, server_default="0"),
        sa.Column("es_opcional", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("es_descontable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], name="fk_recipe_items_recipe_id"),
        sa.ForeignKeyConstraint(
            ["ingredient_id"], ["ingredients.id"], name="fk_recipe_items_ingredient_id"
        ),
        sa.ForeignKeyConstraint(
            ["unit_of_measure_id"],
            ["units_of_measure.id"],
            name="fk_recipe_items_unit_of_measure_id",
        ),
    )
    op.create_index("ix_recipe_items_recipe_id", "recipe_items", ["recipe_id"], unique=False)
    op.create_index(
        "ix_recipe_items_ingredient_id", "recipe_items", ["ingredient_id"], unique=False
    )
    op.create_index(
        "ix_recipe_items_unit_of_measure_id",
        "recipe_items",
        ["unit_of_measure_id"],
        unique=False,
    )

    # --- FKs reales sobre columnas ya existentes ----------------------------
    op.create_foreign_key(
        "fk_product_variants_recipe_id",
        "product_variants",
        "recipes",
        ["recipe_id"],
        ["id"],
    )
    op.create_index(
        "ix_product_variants_recipe_id", "product_variants", ["recipe_id"], unique=False
    )

    op.create_foreign_key(
        "fk_modifiers_ingredient_id",
        "modifiers",
        "ingredients",
        ["ingredient_id"],
        ["id"],
    )
    op.create_index("ix_modifiers_ingredient_id", "modifiers", ["ingredient_id"], unique=False)

    op.create_foreign_key(
        "fk_order_items_recipe_id",
        "order_items",
        "recipes",
        ["recipe_id"],
        ["id"],
    )
    op.create_index("ix_order_items_recipe_id", "order_items", ["recipe_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_order_items_recipe_id", table_name="order_items")
    op.drop_constraint("fk_order_items_recipe_id", "order_items", type_="foreignkey")

    op.drop_index("ix_modifiers_ingredient_id", table_name="modifiers")
    op.drop_constraint("fk_modifiers_ingredient_id", "modifiers", type_="foreignkey")

    op.drop_index("ix_product_variants_recipe_id", table_name="product_variants")
    op.drop_constraint("fk_product_variants_recipe_id", "product_variants", type_="foreignkey")

    op.drop_index("ix_recipe_items_unit_of_measure_id", table_name="recipe_items")
    op.drop_index("ix_recipe_items_ingredient_id", table_name="recipe_items")
    op.drop_index("ix_recipe_items_recipe_id", table_name="recipe_items")
    op.drop_table("recipe_items")

    op.drop_index("uq_recipes_product_vigente", table_name="recipes")
    op.drop_index("ix_recipes_product_id", table_name="recipes")
    op.drop_table("recipes")
