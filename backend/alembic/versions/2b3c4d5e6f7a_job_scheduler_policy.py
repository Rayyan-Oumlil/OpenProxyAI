"""let the job scheduler see which organizations have due work

Revision ID: 2b3c4d5e6f7a
Revises: 1a2b3c4d5e6f
"""

from typing import Sequence, Union

from alembic import op

revision: str = "2b3c4d5e6f7a"
down_revision: Union[str, None] = "1a2b3c4d5e6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
	# Read-only and opt-in per transaction. It widens nothing for a session that does not ask, and a session
	# that can run SQL as the app role can already name any organization in app.current_org_id.
	op.execute("CREATE POLICY rls_job_scheduler ON jobs FOR SELECT USING (current_setting('app.job_scheduler', true) = 'on')")
	op.execute("CREATE INDEX ix_jobs_unfinished ON jobs (run_after, org_id) WHERE status IN ('queued', 'running')")


def downgrade() -> None:
	op.execute("DROP INDEX IF EXISTS ix_jobs_unfinished")
	op.execute("DROP POLICY IF EXISTS rls_job_scheduler ON jobs")
