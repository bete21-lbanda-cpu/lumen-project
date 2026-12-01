"""Store independent simulated-meter image acquisition results."""
import sqlalchemy as sa
from alembic import op

revision = "20261123_stage2f"
down_revision = "20261120_stage1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "image_acquisition",
        sa.Column("acquisition_id", sa.Uuid(), primary_key=True),
        sa.Column("device_id", sa.String(128), nullable=False),
        sa.Column("boot_id", sa.String(32), nullable=False),
        sa.Column("capture_sequence", sa.BigInteger(), nullable=False),
        sa.Column("camera_frame_uptime_ms", sa.BigInteger(), nullable=False),
        sa.Column("server_received_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("substation_id", sa.Integer(), sa.ForeignKey("substation.substation_id"), nullable=False),
        sa.Column("acquisition_source", sa.String(32), nullable=False),
        sa.Column("meter_context", sa.String(32), nullable=False),
        sa.Column("image_reference", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("raw_ocr_text", sa.Text()),
        sa.Column("demand_mw", sa.Numeric(12, 5)),
        sa.Column("ocr_confidence", sa.Float()),
        sa.Column("validation_status", sa.String(20), nullable=False),
        sa.Column("inference_ms", sa.Float()),
        sa.Column("processing_ms", sa.Float(), nullable=False),
        sa.Column("error_detail", sa.Text()),
        sa.UniqueConstraint("device_id", "boot_id", "capture_sequence", name="uq_image_capture_identity"),
        sa.CheckConstraint("capture_sequence > 0 AND camera_frame_uptime_ms >= 0", name="ck_image_capture_sequence"),
        sa.CheckConstraint("completed_utc >= server_received_utc AND processing_ms >= 0 "
                           "AND (inference_ms IS NULL OR inference_ms >= 0)", name="ck_image_capture_timing"),
        sa.CheckConstraint("ocr_confidence IS NULL OR ocr_confidence BETWEEN 0 AND 1",
                           name="ck_image_capture_confidence"),
        sa.CheckConstraint("(validation_status = 'accepted' AND demand_mw IS NOT NULL AND demand_mw >= 0) "
                           "OR (validation_status IN ('rejected', 'ocr_error') AND demand_mw IS NULL)",
                           name="ck_image_capture_result"),
        sa.CheckConstraint("acquisition_source = 'image_based' AND meter_context = 'simulated_meter_lcd'",
                           name="ck_image_capture_source"),
    )
    op.create_index("ix_image_acquisition_station_time", "image_acquisition",
                    ["substation_id", "server_received_utc"])
    op.create_index("ix_image_acquisition_status_time", "image_acquisition",
                    ["validation_status", "server_received_utc"])


def downgrade():
    op.drop_table("image_acquisition")
