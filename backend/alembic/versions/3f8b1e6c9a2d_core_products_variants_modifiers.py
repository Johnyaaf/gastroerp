"""core: products, product_variants, modifier_groups, modifiers, product_modifiers

Revision ID: 3f8b1e6c9a2d
Revises: 9c4a7d2e5f1b
Create Date: 2026-08-08

Incremento 3 del Módulo 01: productos, variantes, grupos de modificadores,
modificadores y su asociación con productos/variantes. Completa el alcance
de 04_MODULE_01_SPEC.md §B.

`product_variants.recipe_id` y `modifiers.ingredient_id` son referencias
futuras a `recipes` e `ingredients` (módulos Recetas e Inventario, fuera de
alcance) — se guardan como UUID simple, sin ForeignKeyConstraint todavía
(decisión del Product Owner).
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "3f8b1e6c9a2d"
down_revision = "9c4a7d2e5f1b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- products -----------------------------------------------------
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kitchen_station_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("sku", sa.String(length=100), nullable=False),
        sa.Column("precio_venta", sa.Numeric(12, 2), nullable=False),
        sa.Column("tiene_receta", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "requiere_preparacion", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("disponible", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_products_company_id"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], name="fk_products_category_id"),
        sa.ForeignKeyConstraint(
            ["kitchen_station_id"], ["kitchen_stations.id"], name="fk_products_kitchen_station_id"
        ),
        sa.UniqueConstraint("company_id", "sku", name="uq_products_company_sku"),
    )
    op.create_index("ix_products_company_id", "products", ["company_id"], unique=False)
    op.create_index("ix_products_category_id", "products", ["category_id"], unique=False)
    op.create_index(
        "ix_products_kitchen_station_id", "products", ["kitchen_station_id"], unique=False
    )

    # --- product_variants ------------------------------------------------
    op.create_table(
        "product_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.Column("precio_venta_override", sa.Numeric(12, 2), nullable=True),
        sa.Column("sku", sa.String(length=100), nullable=True),
        sa.Column("recipe_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("kitchen_station_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name="fk_product_variants_product_id"
        ),
        sa.ForeignKeyConstraint(
            ["kitchen_station_id"],
            ["kitchen_stations.id"],
            name="fk_product_variants_kitchen_station_id",
        ),
        sa.UniqueConstraint("product_id", "nombre", name="uq_product_variants_product_nombre"),
    )
    op.create_index(
        "ix_product_variants_product_id", "product_variants", ["product_id"], unique=False
    )
    op.create_index(
        "ix_product_variants_kitchen_station_id",
        "product_variants",
        ["kitchen_station_id"],
        unique=False,
    )

    # --- modifier_groups ------------------------------------------------
    op.create_table(
        "modifier_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("tipo_seleccion", sa.String(length=10), nullable=False),
        sa.Column("obligatorio", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("min_selecciones", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_selecciones", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name="fk_modifier_groups_company_id"
        ),
    )
    op.create_index(
        "ix_modifier_groups_company_id", "modifier_groups", ["company_id"], unique=False
    )

    # --- modifiers ------------------------------------------------------
    op.create_table(
        "modifiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("modifier_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("precio_adicional", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("ingredient_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cantidad_ingrediente", sa.Numeric(12, 4), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["modifier_group_id"], ["modifier_groups.id"], name="fk_modifiers_modifier_group_id"
        ),
    )
    op.create_index(
        "ix_modifiers_modifier_group_id", "modifiers", ["modifier_group_id"], unique=False
    )

    # --- product_modifiers ------------------------------------------------
    op.create_table(
        "product_modifiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_variant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("modifier_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name="fk_product_modifiers_product_id"
        ),
        sa.ForeignKeyConstraint(
            ["product_variant_id"],
            ["product_variants.id"],
            name="fk_product_modifiers_product_variant_id",
        ),
        sa.ForeignKeyConstraint(
            ["modifier_group_id"],
            ["modifier_groups.id"],
            name="fk_product_modifiers_modifier_group_id",
        ),
    )
    op.create_index(
        "ix_product_modifiers_product_id", "product_modifiers", ["product_id"], unique=False
    )
    op.create_index(
        "ix_product_modifiers_product_variant_id",
        "product_modifiers",
        ["product_variant_id"],
        unique=False,
    )
    op.create_index(
        "ix_product_modifiers_modifier_group_id",
        "product_modifiers",
        ["modifier_group_id"],
        unique=False,
    )
    # Dos índices únicos parciales (NULL no es igual a NULL en SQL, así que
    # una UniqueConstraint simple no evitaría duplicados cuando
    # product_variant_id es NULL).
    op.create_index(
        "uq_product_modifiers_product_group_sin_variante",
        "product_modifiers",
        ["product_id", "modifier_group_id"],
        unique=True,
        postgresql_where=sa.text("product_variant_id IS NULL"),
    )
    op.create_index(
        "uq_product_modifiers_product_variant_group",
        "product_modifiers",
        ["product_id", "product_variant_id", "modifier_group_id"],
        unique=True,
        postgresql_where=sa.text("product_variant_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_product_modifiers_product_variant_group", table_name="product_modifiers")
    op.drop_index(
        "uq_product_modifiers_product_group_sin_variante", table_name="product_modifiers"
    )
    op.drop_index("ix_product_modifiers_modifier_group_id", table_name="product_modifiers")
    op.drop_index("ix_product_modifiers_product_variant_id", table_name="product_modifiers")
    op.drop_index("ix_product_modifiers_product_id", table_name="product_modifiers")
    op.drop_table("product_modifiers")

    op.drop_index("ix_modifiers_modifier_group_id", table_name="modifiers")
    op.drop_table("modifiers")

    op.drop_index("ix_modifier_groups_company_id", table_name="modifier_groups")
    op.drop_table("modifier_groups")

    op.drop_index("ix_product_variants_kitchen_station_id", table_name="product_variants")
    op.drop_index("ix_product_variants_product_id", table_name="product_variants")
    op.drop_table("product_variants")

    op.drop_index("ix_products_kitchen_station_id", table_name="products")
    op.drop_index("ix_products_category_id", table_name="products")
    op.drop_index("ix_products_company_id", table_name="products")
    op.drop_table("products")
