"""Phase 2 orbital records, retrieval history, stations and predictions.

Revision ID: c410b219ec18
Revises: 8b72f1d4c6a9
"""
from alembic import op
import sqlalchemy as sa

revision = "c410b219ec18"
down_revision = "8b72f1d4c6a9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("orbital_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("object_id", sa.String(128), nullable=False),
        sa.Column("name", sa.String(128)),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("format", sa.String(8), nullable=False),
        sa.Column("epoch", sa.DateTime(timezone=True)),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("normalized", sa.JSON(), nullable=False),
        sa.Column("validation_errors", sa.JSON(), nullable=False),
        sa.Column("raw_response", sa.Text()),
        sa.Column("raw_sha256", sa.String(64)),
        sa.Column("legacy_tle_record_id", sa.Integer(), sa.ForeignKey("tle_records.id"), unique=True),
        sa.UniqueConstraint("object_id", "provider", "fingerprint", name="uq_orbital_record_identity"),
    )
    op.create_index("ix_orbital_records_object_id", "orbital_records", ["object_id"])
    op.create_index("ix_orbital_records_provider", "orbital_records", ["provider"])
    op.create_index("ix_orbital_records_epoch", "orbital_records", ["epoch"])
    op.create_table("retrieval_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("orbital_records.id"), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_response_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("raw_response", sa.Text()),
        sa.Column("raw_sha256", sa.String(64)),
    )
    op.create_index("ix_retrieval_events_record_id", "retrieval_events", ["record_id"])
    op.create_table("provider_request_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("object_id", sa.String(128), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("successful", sa.Boolean()),
        sa.Column("detail", sa.Text()),
    )
    op.create_index("ix_provider_request_events_provider", "provider_request_events", ["provider"])
    op.create_table("ground_stations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("latitude_deg", sa.Float(), nullable=False),
        sa.Column("longitude_deg", sa.Float(), nullable=False),
        sa.Column("altitude_m", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_table("pass_predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("orbital_records.id"), nullable=False),
        sa.Column("station_id", sa.Integer(), sa.ForeignKey("ground_stations.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
    )
    op.create_index("ix_pass_predictions_record_id", "pass_predictions", ["record_id"])

    conn = op.get_bind()
    rows = conn.execute(sa.text("""
        SELECT t.id, s.norad_id, s.name, t.provider, t.line1, t.line2, t.epoch,
               t.retrieved_at, t.fingerprint, t.version, t.validation_errors,
               t.retrieval_count, t.last_seen_at
        FROM tle_records t JOIN satellites s ON s.id = t.satellite_id
    """)).mappings()
    for row in rows:
        statement = sa.text("""
            INSERT INTO orbital_records (object_id,name,provider,format,epoch,retrieved_at,fingerprint,version,
                normalized,validation_errors,raw_response,raw_sha256,legacy_tle_record_id)
            VALUES (:object_id,:name,:provider,'TLE',:epoch,:retrieved_at,:fingerprint,:version,
                :normalized,:errors,NULL,NULL,:legacy_id) RETURNING id
        """).bindparams(sa.bindparam("normalized", type_=sa.JSON), sa.bindparam("errors", type_=sa.JSON))
        record_id = conn.execute(statement, {"object_id": str(row["norad_id"]), "name": row["name"], "provider": row["provider"],
            "epoch": row["epoch"], "retrieved_at": row["retrieved_at"], "fingerprint": row["fingerprint"],
            "version": row["version"],
            "normalized": {"line1": row["line1"], "line2": row["line2"], "legacy_retrieval_count": row["retrieval_count"]},
            "errors": row["validation_errors"] or [], "legacy_id": row["id"]}).scalar_one()
        conn.execute(sa.text("INSERT INTO retrieval_events (record_id,retrieved_at,raw_response_available) VALUES (:id,:at,:available)"),
            {"id": record_id, "at": row["last_seen_at"], "available": False})


def downgrade() -> None:
    raise RuntimeError("Phase 2 records and prediction history are retained; restore a verified backup to downgrade.")
