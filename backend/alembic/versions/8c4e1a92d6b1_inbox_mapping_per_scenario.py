"""allow reused inboxes to map per scenario

Revision ID: 8c4e1a92d6b1
Revises: 0f0e215b5040
Create Date: 2026-12-07 17:05:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = "8c4e1a92d6b1"
down_revision: Union[str, None] = "0f0e215b5040"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("uq_inbox_mapping", "inbox_mappings", type_="unique")
    op.create_unique_constraint(
        "uq_inbox_mapping",
        "inbox_mappings",
        ["experiment_scenario_id", "role", "inbox_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_inbox_mapping", "inbox_mappings", type_="unique")
    op.create_unique_constraint(
        "uq_inbox_mapping",
        "inbox_mappings",
        ["experiment_id", "role", "inbox_id"],
    )
