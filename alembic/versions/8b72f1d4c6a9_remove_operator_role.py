"""remove the operator role and its accounts

Revision ID: 8b72f1d4c6a9
Revises: 329b893441ca
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8b72f1d4c6a9"
down_revision: Union[str, Sequence[str], None] = "329b893441ca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text(
        "UPDATE audit_logs SET user_id = NULL "
        "WHERE user_id IN (SELECT id FROM users WHERE role = 'OPERATOR')"
    ))
    op.execute(sa.text("DELETE FROM users WHERE role = 'OPERATOR'"))

    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE userrole RENAME TO userrole_old")
        op.execute("CREATE TYPE userrole AS ENUM ('ADMIN')")
        op.execute(
            "ALTER TABLE users ALTER COLUMN role TYPE userrole "
            "USING role::text::userrole"
        )
        op.execute("DROP TYPE userrole_old")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE TYPE userrole_new AS ENUM ('ADMIN', 'OPERATOR')")
        op.execute(
            "ALTER TABLE users ALTER COLUMN role TYPE userrole_new "
            "USING role::text::userrole_new"
        )
        op.execute("DROP TYPE userrole")
        op.execute("ALTER TYPE userrole_new RENAME TO userrole")
