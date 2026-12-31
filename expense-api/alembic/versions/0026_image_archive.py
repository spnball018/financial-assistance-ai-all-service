"""receipt and wallet screenshot images age out (receipts/archive.py): kept in full in RECEIPTS_DIR for 60
days, then shrunk and moved to RECEIPTS_ARCHIVE_DIR (another disk) for 180 days, then deleted.
image_state says where the image is now; storage_uri is relative to RECEIPTS_DIR ('full') or to
RECEIPTS_ARCHIVE_DIR ('archived'); 'removed' has no file any more.

Revision ID: 0026
Revises: 0025
"""
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

TABLES = ("receipts", "wallet_screenshots")


def upgrade() -> None:
    for t in TABLES:
        op.execute(f"""
            ALTER TABLE ledger.{t}
              ADD COLUMN image_state text NOT NULL DEFAULT 'full'
                  CHECK (image_state IN ('full', 'archived', 'removed')),
              ADD COLUMN image_state_at timestamptz""")
        op.execute(f"COMMENT ON COLUMN ledger.{t}.image_state IS "
                   "'full: RECEIPTS_DIR/storage_uri; archived: shrunk JPEG at RECEIPTS_ARCHIVE_DIR/storage_uri; "
                   "removed: deleted after the archive period'")


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"ALTER TABLE ledger.{t} DROP COLUMN image_state, DROP COLUMN image_state_at")
