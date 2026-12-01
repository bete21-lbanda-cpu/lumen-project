"""Update demand reading operational data

Revision ID: fb318ec7d222
Revises: 19915e35f9b3
Create Date: 2026-09-10 20:22:21.512774

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "fb318ec7d222"
down_revision: Union[str, Sequence[str], None] = "19915e35f9b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.alter_column(
        "demand_reading",
        "demand_mw",
        existing_type=sa.Numeric(
            precision=6,
            scale=2
        ),
        type_=sa.Numeric(
            precision=10,
            scale=3
        ),
        existing_nullable=False
    )

    op.alter_column(
        "demand_reading",
        "source",
        existing_type=sa.VARCHAR(length=30),
        type_=sa.String(length=20),
        existing_nullable=False
    )

    op.alter_column(
        "demand_reading",
        "confidence",
        existing_type=sa.Numeric(
            precision=5,
            scale=2
        ),
        nullable=False
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.alter_column(
        "demand_reading",
        "confidence",
        existing_type=sa.Numeric(
            precision=5,
            scale=2
        ),
        nullable=True
    )

    op.alter_column(
        "demand_reading",
        "source",
        existing_type=sa.String(length=20),
        type_=sa.VARCHAR(length=30),
        existing_nullable=False
    )

    op.alter_column(
        "demand_reading",
        "demand_mw",
        existing_type=sa.Numeric(
            precision=10,
            scale=3
        ),
        type_=sa.NUMERIC(
            precision=6,
            scale=2
        ),
        existing_nullable=False
    )