"""Design refresh: product image_url.

Idempotent like previous migrations (0001 uses create_all from current
models, so the column may already exist on fresh installs). Existing
seed products get their local illustration path here too, so upgraded
databases show images without needing a re-seed (the seed also sets it).
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_product_image_url"
down_revision = "0007_hardware_setup_email"
branch_labels = None
depends_on = None

# Seed product name -> local illustration shipped with the frontend.
SEED_IMAGES = {
    "Salade Marocaine": "/products/salade-marocaine.svg",
    "Harira": "/products/harira.svg",
    "Tajine Poulet Citron": "/products/tajine-poulet.svg",
    "Couscous Royal": "/products/couscous-royal.svg",
    "Brochettes Mixtes": "/products/brochettes-mixtes.svg",
    "Pastilla Poulet": "/products/pastilla-poulet.svg",
    "Cornes de Gazelle": "/products/cornes-de-gazelle.svg",
    "Thé à la Menthe": "/products/the-menthe.svg",
    "Jus d'Avocat": "/products/jus-avocat.svg",
}


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "products" not in insp.get_table_names():
        return
    have = {c["name"] for c in insp.get_columns("products")}
    if "image_url" not in have:
        with op.batch_alter_table("products") as batch:
            batch.add_column(sa.Column("image_url", sa.String(500),
                                       nullable=True))
    for name, image_url in SEED_IMAGES.items():
        bind.execute(
            sa.text("UPDATE products SET image_url = :img "
                    "WHERE name = :name AND "
                    "(image_url IS NULL OR image_url <> :img)"),
            {"img": image_url, "name": name},
        )


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "products" not in insp.get_table_names():
        return
    have = {c["name"] for c in insp.get_columns("products")}
    if "image_url" in have:
        with op.batch_alter_table("products") as batch:
            batch.drop_column("image_url")
