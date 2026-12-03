"""add organization work identities

Revision ID: d364328672b9
Revises: f855f54c0854
Create Date: 2026-11-26 03:49:44.738383

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd364328672b9'
down_revision: Union[str, Sequence[str], None] = 'f855f54c0854'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # Add organization namespace.

    op.add_column(
        "tenants",
        sa.Column(
            "slug",
            sa.String(length=63),
            nullable=True,
        ),
    )

    op.create_unique_constraint(
        "uq_tenants_slug",
        "tenants",
        ["slug"],
    )

    op.create_check_constraint(
        "ck_tenants_slug_format",
        "tenants",
        """
        slug IS NULL OR (
            slug = lower(slug)
            AND slug ~ '^[a-z0-9]([a-z0-9-]*[a-z0-9])?$'
        )
        """,
    )

    # Add globally unique work account identity.

    op.add_column(
        "users",
        sa.Column(
            "work_email",
            sa.String(length=255),
            nullable=True,
        ),
    )

    op.create_unique_constraint(
        "uq_users_work_email",
        "users",
        ["work_email"],
    )

    op.create_check_constraint(
        "ck_users_work_email_normalized",
        "users",
        """
        work_email IS NULL OR (
            work_email = lower(work_email)
            AND work_email = btrim(work_email)
            AND length(work_email) > 0
        )
        """,
    )


def downgrade() -> None:

    # Remove work identity constraints.

    op.drop_constraint(
        "ck_users_work_email_normalized",
        "users",
        type_="check",
    )

    op.drop_constraint(
        "uq_users_work_email",
        "users",
        type_="unique",
    )

    op.drop_column(
        "users",
        "work_email",
    )

    # Remove organization namespace constraints.

    op.drop_constraint(
        "ck_tenants_slug_format",
        "tenants",
        type_="check",
    )

    op.drop_constraint(
        "uq_tenants_slug",
        "tenants",
        type_="unique",
    )

    op.drop_column(
        "tenants",
        "slug",
    )

