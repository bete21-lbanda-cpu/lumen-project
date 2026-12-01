"""Stage 1 session, station observations and durable capture attempts.

Prepared only. Back up and inspect the live database before applying.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261120_stage1"
down_revision = "create_users_table"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "replay_session",
        sa.Column("session_id", sa.String(36), primary_key=True),
        sa.Column("dataset_id", sa.String(40), nullable=False),
        sa.Column("start_timestamp", sa.DateTime(timezone=False), nullable=False),
        sa.Column("end_timestamp", sa.DateTime(timezone=False), nullable=False),
        sa.Column("wall_interval_seconds", sa.Integer, nullable=False),
        sa.Column("next_sequence", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("next_due_at", sa.DateTime(timezone=True)),
        sa.Column("last_advanced_at", sa.DateTime(timezone=True)),
        sa.Column("camera_status", sa.String(30), nullable=False),
        sa.Column("camera_checked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("wall_interval_seconds > 0"),
        sa.CheckConstraint("next_sequence >= 0"),
        sa.CheckConstraint("end_timestamp >= start_timestamp"),
    )
    op.create_table(
        "capture_attempt",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("replay_session.session_id"), nullable=False),
        sa.Column("source_sequence", sa.Integer, nullable=False),
        sa.Column("station_name", sa.String(100), nullable=False),
        sa.Column("observation_timestamp", sa.DateTime(timezone=False), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ocr_started_at", sa.DateTime(timezone=True)),
        sa.Column("ocr_completed_at", sa.DateTime(timezone=True)),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("image_reference", sa.Text, nullable=False),
        sa.Column("image_hash", sa.String(64), nullable=False),
        sa.Column("raw_ocr_text", sa.String(30)),
        sa.Column("demand_mw", sa.Numeric(12, 5)),
        sa.Column("acquisition_source", sa.String(30), nullable=False),
        sa.Column("reader_name", sa.String(50)),
        sa.Column("reader_version", sa.String(80)),
        sa.Column("validation_status", sa.String(30), nullable=False),
        sa.Column("rejection_reason", sa.String(200)),
        sa.Column("timing_verified", sa.Boolean, nullable=False),
        sa.Column("processing_attempts", sa.Integer, nullable=False),
        sa.UniqueConstraint("session_id", "source_sequence", "image_hash", name="uq_capture_frame_interval"),
    )
    op.create_index("ix_capture_pending", "capture_attempt", ["validation_status", "id"])
    op.create_index("ix_capture_source", "capture_attempt", ["session_id", "source_sequence"])
    op.create_table(
        "replay_station_observation",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("replay_session.session_id"), nullable=False),
        sa.Column("source_sequence", sa.Integer, nullable=False),
        sa.Column("station_name", sa.String(100), nullable=False),
        sa.Column("observation_timestamp", sa.DateTime(timezone=False), nullable=False),
        sa.Column("demand_mw", sa.Numeric(12, 5)),
        sa.Column("acquisition_source", sa.String(40), nullable=False),
        sa.Column("validation_status", sa.String(20), nullable=False),
        sa.Column("capture_attempt_id", sa.Integer, sa.ForeignKey("capture_attempt.id")),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("session_id", "source_sequence", "station_name", name="uq_replay_station_sequence"),
        sa.UniqueConstraint("session_id", "observation_timestamp", "station_name", name="uq_replay_station_time"),
    )
    op.create_index("ix_replay_station_source_time", "replay_station_observation", ["session_id", "observation_timestamp"])


def downgrade():
    op.drop_index("ix_replay_station_source_time", table_name="replay_station_observation")
    op.drop_table("replay_station_observation")
    op.drop_index("ix_capture_source", table_name="capture_attempt")
    op.drop_index("ix_capture_pending", table_name="capture_attempt")
    op.drop_table("capture_attempt")
    op.drop_table("replay_session")
