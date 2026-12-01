"""Repair imaging_slice on databases that ran an earlier draft of a7c4e91b2f30

Some databases applied a7c4e91b2f30 while it still created a UUID `id` (with no
database default) and a `size_cm` column. Alembic treats that revision as done,
so the fix has to be its own revision. On a database that already has the
correct table, nothing here changes it. No rows are deleted.

Revision ID: c3f8a2d47b91
Revises: a7c4e91b2f30
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'c3f8a2d47b91'
down_revision: Union[str, None] = 'a7c4e91b2f30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Plain PostgreSQL rather than Python inspection, so `--sql` renders it too.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'imaging_slice'
                  AND column_name = 'id' AND data_type = 'uuid'
            ) THEN
                ALTER TABLE imaging_slice DROP COLUMN id;
                -- Numbers any existing rows as it is added.
                ALTER TABLE imaging_slice ADD COLUMN id BIGSERIAL PRIMARY KEY;
            END IF;

            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'imaging_slice'
                  AND column_name = 'size_cm'
            ) THEN
                -- Keep the column if it holds values; it is nullable and unused.
                IF NOT EXISTS (SELECT 1 FROM imaging_slice WHERE size_cm IS NOT NULL) THEN
                    ALTER TABLE imaging_slice DROP COLUMN size_cm;
                END IF;
            END IF;
        END $$;
        """
    )
    op.execute('CREATE INDEX IF NOT EXISTS ix_imaging_slice_id ON imaging_slice (id)')


def downgrade() -> None:
    # Nothing to undo: a7c4e91b2f30 describes this same schema.
    pass
