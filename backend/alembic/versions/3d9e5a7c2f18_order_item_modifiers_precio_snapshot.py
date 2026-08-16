"""order_item_modifiers: snapshot de precio_adicional

Revision ID: 3d9e5a7c2f18
Revises: 7c2b4f8e1a63
Create Date: 2026-08-16

Módulo 02, Incremento 2 (06_MODULE_02_SPEC.md §D, corrección post-Incremento
1): `order_item_modifiers` no tenía columna de precio propia — un gap real
detectado al cerrar el Incremento 1, no una decisión de negocio nueva. Sin
esta columna, el total de una orden ya cerrada cambiaría si alguien edita
`modifiers.precio_adicional` después — viola el mismo principio de precio
histórico fijo que ya protegía a `order_items.precio_unitario`.

Se agrega nullable primero, se hace backfill copiando el precio ACTUAL de
`modifiers` para cualquier fila preexistente (la mejor aproximación posible
para datos ya escritos sin este campo — no hay forma de recuperar el precio
que tenía el modificador en el momento exacto en que se agregó cada fila
histórica), y recién then se vuelve NOT NULL.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "3d9e5a7c2f18"
down_revision = "7c2b4f8e1a63"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "order_item_modifiers",
        sa.Column("precio_adicional", sa.Numeric(12, 2), nullable=True),
    )
    op.execute(
        """
        UPDATE order_item_modifiers oim
        SET precio_adicional = m.precio_adicional
        FROM modifiers m
        WHERE oim.modifier_id = m.id AND oim.precio_adicional IS NULL
        """
    )
    op.alter_column("order_item_modifiers", "precio_adicional", nullable=False)


def downgrade() -> None:
    op.drop_column("order_item_modifiers", "precio_adicional")
