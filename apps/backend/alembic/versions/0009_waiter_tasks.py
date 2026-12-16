"""Waiter tasks: user-targeted notifications/events + tasks permissions.

Idempotent like previous migrations (0001 uses create_all from current
models, so the columns may already exist on fresh installs). Also seeds
tasks.view / tasks.claim / tasks.manage into existing roles so upgraded
databases get the same RBAC as a fresh seed (mirrors app/seed.py:
WAITER gets view+claim, MANAGER/OWNER/SUPER_ADMIN get all three).
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_waiter_tasks"
down_revision = "0008_product_image_url"
branch_labels = None
depends_on = None

# permission -> roles that receive it on upgrade (mirrors app/seed.py)
PERMISSION_ROLES = {
    "tasks.view": ["WAITER", "MANAGER", "OWNER", "SUPER_ADMIN"],
    "tasks.claim": ["WAITER", "MANAGER", "OWNER", "SUPER_ADMIN"],
    "tasks.manage": ["MANAGER", "OWNER", "SUPER_ADMIN"],
}

# table -> user-targeting column added by this migration
TARGET_COLUMNS = ("staff_notifications", "realtime_events")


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
    for table in TARGET_COLUMNS:
        if table not in existing:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        if "target_user_id" not in have:
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column(
                    "target_user_id", sa.Integer(),
                    sa.ForeignKey("users.id",
                                  name=f"fk_{table}_target_user_id"),
                    nullable=True))
        # Index for per-user lookups (ignore if it already exists).
        try:
            op.create_index(f"ix_{table}_target_user_id", table,
                            ["target_user_id"])
        except Exception:
            pass
    _seed_permissions(bind)


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    if {"permissions", "role_permissions"} <= existing:
        for perm_name in PERMISSION_ROLES:
            row = bind.execute(sa.text(
                "SELECT id FROM permissions WHERE name = :n"),
                {"n": perm_name}).first()
            if row is not None:
                bind.execute(sa.text(
                    "DELETE FROM role_permissions WHERE permission_id = :p"),
                    {"p": row[0]})
                bind.execute(sa.text(
                    "DELETE FROM permissions WHERE id = :p"), {"p": row[0]})
    for table in TARGET_COLUMNS:
        if table not in existing:
            continue
        try:
            op.drop_index(f"ix_{table}_target_user_id", table_name=table)
        except Exception:
            pass
        have = {c["name"] for c in sa.inspect(bind).get_columns(table)}
        if "target_user_id" in have:
            with op.batch_alter_table(table) as batch:
                batch.drop_column("target_user_id")
