"""ingredients pasa a company-scoped, nueva tabla ingredient_stocks

Revision ID: cae673c84a1e
Revises: cacd4a36ee74
Create Date: 2026-08-27

Corrección real (10_MODULE_04_SPEC.md v1.3 §D), encontrada al construir el
Incremento 2, antes de que el Incremento 3 lo hiciera irreversible en
producción: `ingredients` había quedado location-scoped en el Incremento 1,
pero `recipes` es de empresa — eso hacía que `recipe_items.ingredient_id`
solo pudiera apuntar a la fila de UN local específico, rompiendo la receta
para cualquier otro local que vendiera el mismo producto.

Se separa la *definición* del ingrediente (empresa: `ingredients`, ahora
solo `nombre`/`unit_of_measure_id`/`activo`) del *stock físico* (local:
`ingredient_stocks`, nueva — `stock_actual`/`costo_promedio_ponderado`/
`stock_minimo` por `(ingredient_id, location_id)`, `UNIQUE` en ese par).

Sin migración de datos: se confirmó contra `gastroerp` (dev) y
`gastroerp_test` que ambas tienen 0 filas reales en `ingredients`/
`recipes`/`recipe_items` (el módulo recién se construyó en los dos
incrementos anteriores, sin uso real todavía) — una migración estructural
simple alcanza, no hace falta backfill de `ingredient_stocks` a partir de
filas viejas de `ingredients`.

`fk_recipe_items_ingredient_id`/`fk_modifiers_ingredient_id` (agregadas en
el Incremento 2) siguen apuntando a `ingredients.id`, columna que no
cambia — no requieren ningún ajuste.

El downgrade es solo estructural (no restaura datos, mismo criterio ya
documentado en migraciones anteriores de este módulo): `location_id`
vuelve a `ingredients` como NULLABLE (no se puede reconstruir un valor real
sin datos que revertir), no NOT NULL como en el diseño original v1.0.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "cae673c84a1e"
down_revision = "cacd4a36ee74"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- ingredients: quita location_id y los 3 campos de stock -----------
    op.drop_index("ix_ingredients_location_id", table_name="ingredients")
    op.drop_constraint("fk_ingredients_location_id", "ingredients", type_="foreignkey")
    op.drop_column("ingredients", "location_id")
    op.drop_column("ingredients", "stock_actual")
    op.drop_column("ingredients", "costo_promedio_ponderado")
    op.drop_column("ingredients", "stock_minimo")

    # --- ingredient_stocks (nueva) -----------------------------------------
    op.create_table(
        "ingredient_stocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stock_actual", sa.Numeric(12, 4), nullable=False, server_default="0"),
        sa.Column(
            "costo_promedio_ponderado", sa.Numeric(12, 4), nullable=False, server_default="0"
        ),
        sa.Column("stock_minimo", sa.Numeric(12, 4), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"], ["ingredients.id"], name="fk_ingredient_stocks_ingredient_id"
        ),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_ingredient_stocks_location_id"
        ),
        sa.UniqueConstraint(
            "ingredient_id", "location_id", name="uq_ingredient_stocks_ingredient_location"
        ),
    )
    op.create_index(
        "ix_ingredient_stocks_ingredient_id", "ingredient_stocks", ["ingredient_id"], unique=False
    )
    op.create_index(
        "ix_ingredient_stocks_location_id", "ingredient_stocks", ["location_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_ingredient_stocks_location_id", table_name="ingredient_stocks")
    op.drop_index("ix_ingredient_stocks_ingredient_id", table_name="ingredient_stocks")
    op.drop_table("ingredient_stocks")

    # Solo estructural: sin datos que restaurar, location_id vuelve NULLABLE
    # (el diseño original v1.0 la tenía NOT NULL, pero no hay backfill
    # posible en un downgrade).
    op.add_column(
        "ingredients", sa.Column("stock_minimo", sa.Numeric(12, 4), nullable=False, server_default="0")
    )
    op.add_column(
        "ingredients",
        sa.Column("costo_promedio_ponderado", sa.Numeric(12, 4), nullable=False, server_default="0"),
    )
    op.add_column(
        "ingredients", sa.Column("stock_actual", sa.Numeric(12, 4), nullable=False, server_default="0")
    )
    op.add_column(
        "ingredients", sa.Column("location_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_ingredients_location_id", "ingredients", "locations", ["location_id"], ["id"]
    )
    op.create_index("ix_ingredients_location_id", "ingredients", ["location_id"], unique=False)
