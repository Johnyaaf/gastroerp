"""caja: payments.propina

Revision ID: 2b9e4a52b6b2
Revises: a9a2208a6656
Create Date: 2026-08-27

Ajuste mínimo detectado en la auditoría previa al frontend de Caja
(08_MODULE_03_CAJA_SPEC.md v1.6 §F.4b): la propina es un concepto
monetario independiente de la venta — nunca debe sumar a
`orders.total`/`payments.monto` (lo que se usa para el cuadre), pero debe
poder registrarse en el mismo pago (una orden puede tener N pagos, la
propina puede depender del medio). Agrega `payments.propina NUMERIC(12,2)
NOT NULL DEFAULT 0` — columna aditiva, sin impacto en filas existentes
(quedan en 0, equivalente a "sin propina", que es su estado real hoy).

No agrega permisos nuevos: `payments.create` ya cubre el registro de
propina (mismo pago, mismo permiso).
"""

import sqlalchemy as sa
from alembic import op

revision = "2b9e4a52b6b2"
down_revision = "a9a2208a6656"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payments",
        sa.Column("propina", sa.Numeric(12, 2), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("payments", "propina")
