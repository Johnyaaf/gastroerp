"""caja: payments

Revision ID: a9a2208a6656
Revises: f9ce80347820
Create Date: 2026-08-26

Resto del Incremento 2 del Módulo 03 (08_MODULE_03_CAJA_SPEC.md v1.3 §D):
tabla `payments` — registrar un pago contra una orden, cálculo de vuelto
server-side, cuadre exacto para `orders.close`. `payments.create` y
`orders.close` ya estaban sembrados en el catálogo desde
`2531fba1f0b5` (Incremento 1) sin caso de uso real hasta ahora — esta
migración NO agrega permisos nuevos, solo la tabla que les da uso real.

`payments.cash_session_id`/`usuario_id` NOT NULL (§D2/D5: todo pago
requiere turno abierto y usuario explícito, sin excepción).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a9a2208a6656"
down_revision = "f9ce80347820"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cash_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_method_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pos_terminal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("usuario_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("monto", sa.Numeric(12, 2), nullable=False),
        sa.Column("monto_recibido", sa.Numeric(12, 2), nullable=True),
        sa.Column("vuelto", sa.Numeric(12, 2), nullable=True),
        sa.Column("numero_operacion", sa.String(length=100), nullable=True),
        sa.Column("codigo_autorizacion", sa.String(length=100), nullable=True),
        sa.Column("referencia_transferencia", sa.String(length=100), nullable=True),
        sa.Column("cancellation_reason_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cancelacion_detalle", sa.Text(), nullable=True),
        sa.Column("anulado", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("anulado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("anulado_por", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_payments_order_id"),
        sa.ForeignKeyConstraint(
            ["cash_session_id"], ["cash_sessions.id"], name="fk_payments_cash_session_id"
        ),
        sa.ForeignKeyConstraint(
            ["payment_method_id"], ["payment_methods.id"], name="fk_payments_payment_method_id"
        ),
        sa.ForeignKeyConstraint(
            ["pos_terminal_id"], ["pos_terminals.id"], name="fk_payments_pos_terminal_id"
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["users.id"], name="fk_payments_usuario_id"),
        sa.ForeignKeyConstraint(
            ["cancellation_reason_id"],
            ["cancellation_reasons.id"],
            name="fk_payments_cancellation_reason_id",
        ),
        sa.ForeignKeyConstraint(["anulado_por"], ["users.id"], name="fk_payments_anulado_por"),
    )
    op.create_index("ix_payments_order_id", "payments", ["order_id"], unique=False)
    op.create_index("ix_payments_cash_session_id", "payments", ["cash_session_id"], unique=False)
    op.create_index("ix_payments_payment_method_id", "payments", ["payment_method_id"], unique=False)
    op.create_index("ix_payments_pos_terminal_id", "payments", ["pos_terminal_id"], unique=False)
    op.create_index("ix_payments_usuario_id", "payments", ["usuario_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_payments_usuario_id", table_name="payments")
    op.drop_index("ix_payments_pos_terminal_id", table_name="payments")
    op.drop_index("ix_payments_payment_method_id", table_name="payments")
    op.drop_index("ix_payments_cash_session_id", table_name="payments")
    op.drop_index("ix_payments_order_id", table_name="payments")
    op.drop_table("payments")
