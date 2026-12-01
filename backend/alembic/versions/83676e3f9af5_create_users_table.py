"""Create users table

Revision ID: create_users_table
Revises: cde5bb921db3
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "create_users_table"
down_revision: Union[str, Sequence[str], None] = "cde5bb921db3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_table(
        "users",

        sa.Column(
            "user_id",
            sa.Integer(),
            autoincrement=True,
            nullable=False
        ),

        sa.Column(
            "username",
            sa.String(length=50),
            nullable=False
        ),

        sa.Column(
            "password_hash",
            sa.String(length=255),
            nullable=False
        ),

        sa.Column(
            "role",
            sa.String(length=30),
            nullable=False,
            server_default="operator"
        ),

        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true()
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False
        ),

        sa.PrimaryKeyConstraint("user_id")
    )

    op.create_index(
        "ix_users_username",
        "users",
        ["username"],
        unique=True
    )


def downgrade() -> None:

    op.drop_index(
        "ix_users_username",
        table_name="users"
    )

    op.drop_table("users")