"""Milestone 6: backup records, notification targeting/read-state/
preferences, persisted real-time events, reservation reminder flag.

Idempotent like previous migrations (0001 uses create_all from current
models, so tables/columns may already exist on fresh installs). Also
seeds the new permissions into existing roles so upgraded databases get
the same RBAC as a fresh seed.
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_backup_notifications_realtime"
down_revision = "0005_cash_customers_delivery_employees"
branch_labels = None
depends_on = None

TABLES = {
    "notification_reads": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("notification_id", sa.Integer(), {"fk": "staff_notifications.id"}),
        ("user_id", sa.Integer(), {"fk": "users.id"}),
        ("read_at", sa.DateTime(timezone=True), {}),
    ],
    "notification_preferences": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("user_id", sa.Integer(), {"fk": "users.id"}),
        ("type", sa.String(40), {}),
        ("enabled", sa.Boolean(), {}),
    ],
    "backup_records": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("filename", sa.String(255), {"nullable": True}),
        ("kind", sa.String(20), {}),
        ("status", sa.String(20), {}),
        ("dialect", sa.String(20), {}),
        ("encrypted", sa.Boolean(), {}),
        ("size_bytes", sa.Integer(), {"nullable": True}),
        ("sha256", sa.String(80), {"nullable": True}),
        ("manifest", sa.JSON(), {"nullable": True}),
        ("error", sa.Text(), {"nullable": True}),
        ("created_by", sa.Integer(), {"fk": "users.id", "nullable": True}),
        ("created_at", sa.DateTime(timezone=True), {}),
        ("verified_at", sa.DateTime(timezone=True), {"nullable": True}),
        ("restored_at", sa.DateTime(timezone=True), {"nullable": True}),
        ("restored_by", sa.Integer(), {"fk": "users.id", "nullable": True}),
    ],
    "realtime_events": [
        ("id", sa.Integer(), {"primary_key": True}),
        ("type", sa.String(60), {}),
        ("entity_type", sa.String(40), {"nullable": True}),
        ("entity_id", sa.Integer(), {"nullable": True}),
        ("payload", sa.JSON(), {"nullable": True}),
        ("target_roles", sa.JSON(), {"nullable": True}),
        ("created_at", sa.DateTime(timezone=True), {}),
    ],
}

NEW_COLUMNS = {
    "staff_notifications": [
        ("entity_type", sa.String(40), None),
        ("entity_id", sa.Integer(), None),
        ("target_roles", sa.JSON(), None),
        ("dedupe_key", sa.String(160), None),
        ("priority", sa.String(20), None),
    ],
    "reservations": [
        ("reminder_sent_at", sa.DateTime(timezone=True), None),
    ],
}

# permission -> roles that receive it on upgrade (mirrors app/seed.py)
PERMISSION_ROLES = {
    "notifications.view": ["SUPER_ADMIN", "OWNER", "MANAGER", "CASHIER",
                           "WAITER", "KITCHEN", "INVENTORY_MANAGER",
                           "DELIVERY_DRIVER"],
    "notifications.manage": ["SUPER_ADMIN", "OWNER", "MANAGER"],
    "backups.view": ["SUPER_ADMIN", "OWNER", "MANAGER"],
    "backups.manage": ["SUPER_ADMIN", "OWNER", "MANAGER"],
    "backups.restore": ["SUPER_ADMIN", "OWNER"],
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
    for table, cols in TABLES.items():
        if table not in existing:
            op.create_table(table, *[_col(n, t, o) for n, t, o in cols])
    for table, cols in NEW_COLUMNS.items():
        if table not in existing:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for name, type_, fk in cols:
                if name not in have:
                    args = [name, type_]
                    if fk:
                        args.append(sa.ForeignKey(fk))
                    batch.add_column(sa.Column(*args, nullable=True))
    # Unique dedupe guard (ignore if the index/constraint already exists).
    try:
        op.create_index("uq_staff_notifications_dedupe_key",
                        "staff_notifications", ["dedupe_key"], unique=True)
    except Exception:
        pass
    _seed_permissions(bind)


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    try:
        op.drop_index("uq_staff_notifications_dedupe_key",
                      table_name="staff_notifications")
    except Exception:
        pass
    for table, cols in NEW_COLUMNS.items():
        if table not in existing:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for name, _, _ in cols:
                if name in have:
                    batch.drop_column(name)
    for table in reversed(list(TABLES)):
        if table in existing:
            op.drop_table(table)
