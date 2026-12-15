"""tables, dining areas, reservations (milestone 2)"""
from alembic import op
import sqlalchemy as sa
revision="0002_tables_reservations"; down_revision="0001_initial"; branch_labels=None; depends_on=None

def upgrade():
    bind=op.get_bind(); insp=sa.inspect(bind); existing=set(insp.get_table_names())
    # 0001 used create_all from live metadata, so fresh DBs may already have these.
    if "dining_areas" not in existing:
        op.create_table("dining_areas",
            sa.Column("id",sa.Integer(),primary_key=True),
            sa.Column("name",sa.String(120),nullable=False,unique=True),
            sa.Column("is_active",sa.Boolean(),nullable=True),
            sa.Column("sort_order",sa.Integer(),nullable=True))
    if "restaurant_tables" not in existing:
        op.create_table("restaurant_tables",
            sa.Column("id",sa.Integer(),primary_key=True),
            sa.Column("area_id",sa.Integer(),sa.ForeignKey("dining_areas.id"),nullable=False),
            sa.Column("name",sa.String(40),nullable=False),
            sa.Column("capacity",sa.Integer(),nullable=True),
            sa.Column("status",sa.String(30),nullable=True),
            sa.Column("waiter_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=True),
            sa.Column("pos_x",sa.Integer(),nullable=True),
            sa.Column("pos_y",sa.Integer(),nullable=True),
            sa.Column("deleted_at",sa.DateTime(timezone=True),nullable=True))
        op.create_index("ix_restaurant_tables_area_id","restaurant_tables",["area_id"])
    if "reservations" not in existing:
        op.create_table("reservations",
            sa.Column("id",sa.Integer(),primary_key=True),
            sa.Column("table_id",sa.Integer(),sa.ForeignKey("restaurant_tables.id"),nullable=True),
            sa.Column("customer_name",sa.String(120),nullable=False),
            sa.Column("phone",sa.String(30),nullable=True),
            sa.Column("party_size",sa.Integer(),nullable=False),
            sa.Column("starts_at",sa.DateTime(timezone=True),nullable=False),
            sa.Column("ends_at",sa.DateTime(timezone=True),nullable=False),
            sa.Column("status",sa.String(20),nullable=True),
            sa.Column("notes",sa.Text(),nullable=True),
            sa.Column("order_id",sa.Integer(),sa.ForeignKey("orders.id"),nullable=True),
            sa.Column("created_by",sa.Integer(),sa.ForeignKey("users.id"),nullable=True),
            sa.Column("created_at",sa.DateTime(timezone=True),nullable=True))
        op.create_index("ix_reservations_table_id","reservations",["table_id"])
        op.create_index("ix_reservations_starts_at","reservations",["starts_at"])
    cols={c["name"] for c in insp.get_columns("orders")}
    with op.batch_alter_table("orders") as batch:
        if "table_id" not in cols:
            batch.add_column(sa.Column("table_id",sa.Integer(),sa.ForeignKey("restaurant_tables.id"),nullable=True))
        if "waiter_id" not in cols:
            batch.add_column(sa.Column("waiter_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=True))

def downgrade():
    bind=op.get_bind(); insp=sa.inspect(bind)
    cols={c["name"] for c in insp.get_columns("orders")}
    with op.batch_alter_table("orders") as batch:
        if "waiter_id" in cols: batch.drop_column("waiter_id")
        if "table_id" in cols: batch.drop_column("table_id")
    for t in ("reservations","restaurant_tables","dining_areas"):
        if t in insp.get_table_names(): op.drop_table(t)
