"""QR ordering: settings, table QR tokens, notifications, order source (milestone 3.5)"""
from alembic import op
import sqlalchemy as sa
revision = "0004_qr_ordering"
down_revision = "0003_inventory_recipes_suppliers"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind(); insp = sa.inspect(bind); existing = set(insp.get_table_names())
    if "app_settings" not in existing:
        op.create_table("app_settings",
            sa.Column("key", sa.String(80), primary_key=True),
            sa.Column("value", sa.Text(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    if "table_qr_tokens" not in existing:
        op.create_table("table_qr_tokens",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("table_id", sa.Integer(), sa.ForeignKey("restaurant_tables.id"), nullable=True),
            sa.Column("kind", sa.String(20), nullable=True),
            sa.Column("token_hash", sa.String(80), nullable=False, unique=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index("ix_table_qr_tokens_table_id", "table_qr_tokens", ["table_id"])
        op.create_index("ix_table_qr_tokens_token_hash", "table_qr_tokens", ["token_hash"])
        op.create_index("ix_table_qr_tokens_is_active", "table_qr_tokens", ["is_active"])
    if "staff_notifications" not in existing:
        op.create_table("staff_notifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("type", sa.String(40), nullable=False),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("message", sa.Text(), nullable=True),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
            sa.Column("is_read", sa.Boolean(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index("ix_staff_notifications_type", "staff_notifications", ["type"])
        op.create_index("ix_staff_notifications_order_id", "staff_notifications", ["order_id"])
        op.create_index("ix_staff_notifications_is_read", "staff_notifications", ["is_read"])
        op.create_index("ix_staff_notifications_created_at", "staff_notifications", ["created_at"])
    cols = {c["name"] for c in insp.get_columns("orders")}
    with op.batch_alter_table("orders") as batch:
        if "source" not in cols:
            batch.add_column(sa.Column("source", sa.String(20), nullable=True,
                                       server_default="POS"))
        if "idempotency_key" not in cols:
            batch.add_column(sa.Column("idempotency_key", sa.String(80), nullable=True))
        if "tracking_token_hash" not in cols:
            batch.add_column(sa.Column("tracking_token_hash", sa.String(80), nullable=True))
    if "idempotency_key" not in cols:
        op.create_index("ix_orders_idempotency_key", "orders", ["idempotency_key"], unique=True)
    if "tracking_token_hash" not in cols:
        op.create_index("ix_orders_tracking_token_hash", "orders",
                        ["tracking_token_hash"], unique=True)


def downgrade():
    bind = op.get_bind(); insp = sa.inspect(bind); existing = set(insp.get_table_names())
    cols = {c["name"] for c in insp.get_columns("orders")}
    for idx in ("ix_orders_tracking_token_hash", "ix_orders_idempotency_key"):
        try:
            op.drop_index(idx, table_name="orders")
        except Exception:
            pass
    with op.batch_alter_table("orders") as batch:
        for col in ("tracking_token_hash", "idempotency_key", "source"):
            if col in cols:
                batch.drop_column(col)
    for t in ("staff_notifications", "table_qr_tokens", "app_settings"):
        if t in existing:
            op.drop_table(t)
