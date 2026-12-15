"""Milestone 4: cash sessions/movements, customers/loyalty, delivery, employees.

Idempotent like previous migrations (0001 uses create_all from current
models, so tables/columns may already exist on fresh installs).
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_cash_customers_delivery_employees"
down_revision = "0004_qr_ordering"
branch_labels = None
depends_on = None

TABLES = {
    "cash_sessions": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("status", sa.String(20), {}),
        ("opening_float", sa.Numeric(12, 2), {}),
        ("opened_by", sa.Integer(), {"fk": "users.id"}),
        ("opened_at", sa.DateTime(timezone=True), {}),
        ("closed_by", sa.Integer(), {"fk": "users.id", "nullable": True}),
        ("closed_at", sa.DateTime(timezone=True), {"nullable": True}),
        ("counted_cash", sa.Numeric(12, 2), {"nullable": True}),
        ("expected_cash", sa.Numeric(12, 2), {"nullable": True}),
        ("variance", sa.Numeric(12, 2), {"nullable": True}),
        ("notes", sa.Text(), {"nullable": True}),
    ],
    "cash_movements": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("session_id", sa.Integer(), {"fk": "cash_sessions.id"}),
        ("movement_type", sa.String(20), {}),
        ("amount", sa.Numeric(12, 2), {}),
        ("reason", sa.Text(), {}),
        ("created_by", sa.Integer(), {"fk": "users.id", "nullable": True}),
        ("created_at", sa.DateTime(timezone=True), {}),
    ],
    "customers": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("name", sa.String(160), {}),
        ("phone", sa.String(30), {"nullable": True, "unique": True}),
        ("email", sa.String(160), {"nullable": True}),
        ("address", sa.Text(), {"nullable": True}),
        ("notes", sa.Text(), {"nullable": True}),
        ("loyalty_points", sa.Integer(), {}),
        ("is_active", sa.Boolean(), {}),
        ("deleted_at", sa.DateTime(timezone=True), {"nullable": True}),
        ("created_at", sa.DateTime(timezone=True), {}),
    ],
    "loyalty_transactions": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("customer_id", sa.Integer(), {"fk": "customers.id"}),
        ("order_id", sa.Integer(), {"fk": "orders.id", "nullable": True}),
        ("points_delta", sa.Integer(), {}),
        ("reason", sa.Text(), {}),
        ("created_by", sa.Integer(), {"fk": "users.id", "nullable": True}),
        ("created_at", sa.DateTime(timezone=True), {}),
    ],
    "delivery_zones": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("name", sa.String(120), {"unique": True}),
        ("fee", sa.Numeric(12, 2), {}),
        ("min_order", sa.Numeric(12, 2), {}),
        ("estimated_minutes", sa.Integer(), {}),
        ("is_active", sa.Boolean(), {}),
    ],
    "deliveries": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("order_id", sa.Integer(), {"fk": "orders.id", "unique": True}),
        ("customer_id", sa.Integer(), {"fk": "customers.id", "nullable": True}),
        ("zone_id", sa.Integer(), {"fk": "delivery_zones.id", "nullable": True}),
        ("driver_id", sa.Integer(), {"fk": "users.id", "nullable": True}),
        ("address", sa.Text(), {}),
        ("phone", sa.String(30), {"nullable": True}),
        ("fee", sa.Numeric(12, 2), {}),
        ("status", sa.String(20), {}),
        ("payment_on_delivery", sa.Boolean(), {}),
        ("notes", sa.Text(), {"nullable": True}),
        ("created_by", sa.Integer(), {"fk": "users.id", "nullable": True}),
        ("created_at", sa.DateTime(timezone=True), {}),
        ("assigned_at", sa.DateTime(timezone=True), {"nullable": True}),
        ("picked_up_at", sa.DateTime(timezone=True), {"nullable": True}),
        ("delivered_at", sa.DateTime(timezone=True), {"nullable": True}),
    ],
    "employees": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("user_id", sa.Integer(), {"fk": "users.id", "nullable": True,
                                   "unique": True}),
        ("full_name", sa.String(160), {}),
        ("phone", sa.String(30), {"nullable": True}),
        ("email", sa.String(160), {"nullable": True}),
        ("position", sa.String(120), {"nullable": True}),
        ("hire_date", sa.DateTime(timezone=True), {"nullable": True}),
        ("base_salary", sa.Numeric(12, 2), {}),
        ("is_active", sa.Boolean(), {}),
        ("deleted_at", sa.DateTime(timezone=True), {"nullable": True}),
        ("created_at", sa.DateTime(timezone=True), {}),
    ],
    "shifts": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("employee_id", sa.Integer(), {"fk": "employees.id"}),
        ("starts_at", sa.DateTime(timezone=True), {}),
        ("ends_at", sa.DateTime(timezone=True), {}),
        ("role_label", sa.String(120), {"nullable": True}),
        ("status", sa.String(20), {}),
        ("notes", sa.Text(), {"nullable": True}),
    ],
    "attendance": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("employee_id", sa.Integer(), {"fk": "employees.id"}),
        ("clock_in", sa.DateTime(timezone=True), {}),
        ("clock_out", sa.DateTime(timezone=True), {"nullable": True}),
        ("notes", sa.Text(), {"nullable": True}),
    ],
}

NEW_COLUMNS = {
    "orders": [("customer_id", sa.Integer(), "customers.id"),
               ("delivery_fee", sa.Numeric(12, 2), None)],
    "payments": [("cash_session_id", sa.Integer(), "cash_sessions.id"),
                 ("reason", sa.Text(), None)],
}


def _col(name, type_, opts):
    kwargs = {k: v for k, v in opts.items() if k != "fk"}
    kwargs.setdefault("nullable", True)
    if opts.get("primary_key"):
        kwargs["nullable"] = False
    args = [name, type_]
    if opts.get("fk"):
        args.append(sa.ForeignKey(opts["fk"]))
    return sa.Column(*args, **kwargs)


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    for table, cols in TABLES.items():
        if table not in existing:
            op.create_table(table, *[_col(n, t, o) for n, t, o in cols])
    for table, cols in NEW_COLUMNS.items():
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for name, type_, fk in cols:
                if name not in have:
                    args = [name, type_]
                    if fk:
                        args.append(sa.ForeignKey(fk))
                    batch.add_column(sa.Column(*args, nullable=True))


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    for table, cols in NEW_COLUMNS.items():
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for name, _, _ in cols:
                if name in have:
                    batch.drop_column(name)
    for table in reversed(list(TABLES)):
        if table in existing:
            op.drop_table(table)
