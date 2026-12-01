"""Create system forecast table

Revision ID: 286fb2ae798d
Revises: create_historical_replay
Create Date: 2026-09-16 20:05:31.602993

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '286fb2ae798d'
down_revision: Union[str, Sequence[str], None] = 'create_historical_replay'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
