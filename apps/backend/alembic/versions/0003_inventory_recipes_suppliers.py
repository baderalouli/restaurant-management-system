"""inventory, recipes, suppliers, purchase orders (milestone 3)"""
from alembic import op
import sqlalchemy as sa
revision = "0003_inventory_recipes_suppliers"
down_revision = "0002_tables_reservations"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind(); insp = sa.inspect(bind); existing = set(insp.get_table_names())
    # create_all in app lifespan may already have created these on fresh DBs.
    if "suppliers" not in existing:
        op.create_table("suppliers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(160), nullable=False, unique=True),
            sa.Column("contact_name", sa.String(120), nullable=True),
            sa.Column("phone", sa.String(30), nullable=True),
            sa.Column("email", sa.String(160), nullable=True),
            sa.Column("address", sa.Text(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    if "ingredients" not in existing:
        op.create_table("ingredients",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(160), nullable=False, unique=True),
            sa.Column("unit", sa.String(20), nullable=False),
            sa.Column("current_stock", sa.Numeric(14, 3), nullable=True),
            sa.Column("min_stock", sa.Numeric(14, 3), nullable=True),
            sa.Column("unit_cost", sa.Numeric(12, 4), nullable=True),
            sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id"), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index("ix_ingredients_name", "ingredients", ["name"])
    if "stock_movements" not in existing:
        op.create_table("stock_movements",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredients.id"), nullable=False),
            sa.Column("movement_type", sa.String(30), nullable=False),
            sa.Column("quantity_delta", sa.Numeric(14, 3), nullable=False),
            sa.Column("quantity_after", sa.Numeric(14, 3), nullable=False),
            sa.Column("unit_cost", sa.Numeric(12, 4), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("reference_type", sa.String(40), nullable=True),
            sa.Column("reference_id", sa.Integer(), nullable=True),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index("ix_stock_movements_ingredient_id", "stock_movements", ["ingredient_id"])
        op.create_index("ix_stock_movements_movement_type", "stock_movements", ["movement_type"])
        op.create_index("ix_stock_movements_reference_id", "stock_movements", ["reference_id"])
        op.create_index("ix_stock_movements_created_at", "stock_movements", ["created_at"])
    if "recipe_items" not in existing:
        op.create_table("recipe_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
            sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredients.id"), nullable=False),
            sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
            sa.Column("waste_percent", sa.Numeric(5, 2), nullable=True),
            sa.UniqueConstraint("product_id", "ingredient_id"))
        op.create_index("ix_recipe_items_product_id", "recipe_items", ["product_id"])
        op.create_index("ix_recipe_items_ingredient_id", "recipe_items", ["ingredient_id"])
    if "purchase_orders" not in existing:
        op.create_table("purchase_orders",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("order_number", sa.String(30), nullable=False, unique=True),
            sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id"), nullable=False),
            sa.Column("status", sa.String(30), nullable=True),
            sa.Column("total", sa.Numeric(12, 2), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("received_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index("ix_purchase_orders_order_number", "purchase_orders", ["order_number"])
        op.create_index("ix_purchase_orders_supplier_id", "purchase_orders", ["supplier_id"])
    if "purchase_order_items" not in existing:
        op.create_table("purchase_order_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("purchase_order_id", sa.Integer(), sa.ForeignKey("purchase_orders.id"), nullable=False),
            sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredients.id"), nullable=False),
            sa.Column("quantity_ordered", sa.Numeric(14, 3), nullable=False),
            sa.Column("quantity_received", sa.Numeric(14, 3), nullable=True),
            sa.Column("unit_cost", sa.Numeric(12, 4), nullable=False),
            sa.Column("line_total", sa.Numeric(12, 2), nullable=False))
        op.create_index("ix_purchase_order_items_purchase_order_id",
                        "purchase_order_items", ["purchase_order_id"])


def downgrade():
    bind = op.get_bind(); insp = sa.inspect(bind); existing = set(insp.get_table_names())
    for t in ("purchase_order_items", "purchase_orders", "recipe_items",
              "stock_movements", "ingredients", "suppliers"):
        if t in existing:
            op.drop_table(t)
