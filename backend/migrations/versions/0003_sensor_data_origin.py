"""Drop the cross-database sensor_data tag FK and record data origin.

sensor_data is stored in TimescaleDB while tags live in PostgreSQL, so a
foreign key between them rejects valid readings. data_origin separates
real, test, and simulated samples.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_sensor_data_origin"
down_revision = "0002_secure_command_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "sensor_data" not in inspector.get_table_names():
        return

    fk_names = {fk["name"] for fk in inspector.get_foreign_keys("sensor_data")}
    if "sensor_data_tag_id_fkey" in fk_names:
        op.drop_constraint("sensor_data_tag_id_fkey", "sensor_data", type_="foreignkey")

    columns = {col["name"] for col in inspector.get_columns("sensor_data")}
    if "data_origin" not in columns:
        op.add_column(
            "sensor_data",
            sa.Column(
                "data_origin",
                sa.String(length=20),
                nullable=False,
                server_default="real",
            ),
        )
    if "source" not in columns:
        op.add_column(
            "sensor_data", sa.Column("source", sa.String(length=100), nullable=True)
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "sensor_data" not in inspector.get_table_names():
        return
    columns = {col["name"] for col in inspector.get_columns("sensor_data")}
    if "source" in columns:
        op.drop_column("sensor_data", "source")
    if "data_origin" in columns:
        op.drop_column("sensor_data", "data_origin")
