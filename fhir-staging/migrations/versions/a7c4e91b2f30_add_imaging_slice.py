"""Add imaging_slice, a one-to-many child of staging_record

Revision ID: a7c4e91b2f30
Revises: dee03e2e1437
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c4e91b2f30'
down_revision: Union[str, None] = 'dee03e2e1437'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('imaging_slice',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('staging_medical_record_id', sa.BigInteger(), nullable=False),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.Column('nodule', sa.JSON(none_as_null=True), nullable=True),
    sa.Column('file_id', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['staging_medical_record_id'], ['staging_record.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_imaging_slice_id'), 'imaging_slice', ['id'], unique=False)
    op.create_index(op.f('ix_imaging_slice_staging_medical_record_id'), 'imaging_slice', ['staging_medical_record_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_imaging_slice_id'), table_name='imaging_slice')
    op.drop_index(op.f('ix_imaging_slice_staging_medical_record_id'), table_name='imaging_slice')
    op.drop_table('imaging_slice')
