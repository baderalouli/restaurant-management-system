"""Milestone 8: print jobs, product barcode, hardware/setup/email RBAC.

Idempotent like previous migrations (0001 uses create_all from current
models, so the table/column may already exist on fresh installs). Also
seeds the new permissions into existing roles so upgraded databases
get the same RBAC as a fresh seed.
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_hardware_setup_email"
down_revision = "0006_backup_notifications_realtime"
branch_labels = None
depends_on = None

PRINT_JOBS_COLUMNS = [
    ("id", sa.Integer(), {"primary_key": True}),
    ("kind", sa.String(20), {}),
    ("target", sa.String(20), {}),
    ("status", sa.String(20), {}),
    ("order_id", sa.Integer(), {"fk": "orders.id", "nullable": True}),
    ("payload_text", sa.Text(), {}),
    ("error", sa.Text(), {"nullable": True}),
    ("created_by", sa.Integer(), {"fk": "users.id", "nullable": True}),
    ("created_at", sa.DateTime(timezone=True), {}),
    ("sent_at", sa.DateTime(timezone=True), {"nullable": True}),
]

# permission -> roles that receive it on upgrade (mirrors app/seed.py)
PERMISSION_ROLES = {
    "hardware.view": ["SUPER_ADMIN", "OWNER", "MANAGER", "CASHIER"],
    "hardware.manage": ["SUPER_ADMIN", "OWNER", "MANAGER"],
    "hardware.print": ["SUPER_ADMIN", "OWNER", "MANAGER", "CASHIER",
                       "WAITER", "KITCHEN"],
    "restaurant.manage": ["SUPER_ADMIN", "OWNER", "MANAGER"],
    "reports.email": ["SUPER_ADMIN", "OWNER", "MANAGER"],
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


def _seed_permissions(bind):
    insp = sa.inspect(bind)
    if not {"permissions", "roles", "role_permissions"} <= set(
            insp.get_table_names()):
        return
    for perm_name, role_names in PERMISSION_ROLES.items():
        row = bind.execute(sa.text(
            "SELECT id FROM permissions WHERE name = :n"),
            {"n": perm_name}).first()
        if row is None:
            bind.execute(sa.text(
                "INSERT INTO permissions (name) VALUES (:n)"),
                {"n": perm_name})
            row = bind.execute(sa.text(
                "SELECT id FROM permissions WHERE name = :n"),
                {"n": perm_name}).first()
        perm_id = row[0]
        for role_name in role_names:
            role = bind.execute(sa.text(
                "SELECT id FROM roles WHERE name = :n"),
                {"n": role_name}).first()
            if role is None:
                continue
            exists = bind.execute(sa.text(
                "SELECT 1 FROM role_permissions "
                "WHERE role_id = :r AND permission_id = :p"),
                {"r": role[0], "p": perm_id}).first()
            if not exists:
                bind.execute(sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "VALUES (:r, :p)"), {"r": role[0], "p": perm_id})


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    if "print_jobs" not in existing:
        op.create_table("print_jobs",
                        *[_col(n, t, o) for n, t, o in PRINT_JOBS_COLUMNS])
    if "products" in existing:
        have = {c["name"] for c in insp.get_columns("products")}
        if "barcode" not in have:
            with op.batch_alter_table("products") as batch:
                batch.add_column(sa.Column("barcode", sa.String(64),
                                           nullable=True))
    # Unique barcode guard (NULLs stay allowed / distinct).
    try:
        op.create_index("uq_products_barcode", "products", ["barcode"],
                        unique=True)
    except Exception:
        pass
    _seed_permissions(bind)


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    try:
        op.drop_index("uq_products_barcode", table_name="products")
    except Exception:
        pass
    if "products" in existing:
        have = {c["name"] for c in insp.get_columns("products")}
        if "barcode" in have:
            with op.batch_alter_table("products") as batch:
                batch.drop_column("barcode")
    if "print_jobs" in existing:
        op.drop_table("print_jobs")
