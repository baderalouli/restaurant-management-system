"""initial schema (milestone 1)"""
from alembic import op
import app.models  # noqa
from app.database.base import Base
revision="0001_initial"; down_revision=None; branch_labels=None; depends_on=None
def upgrade(): Base.metadata.create_all(bind=op.get_bind())
def downgrade(): Base.metadata.drop_all(bind=op.get_bind())
