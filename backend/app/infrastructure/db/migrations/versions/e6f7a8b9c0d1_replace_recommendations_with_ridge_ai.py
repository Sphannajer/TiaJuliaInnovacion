"""Replace legacy recommendations/weekly forecasts with Ridge daily AI inference.

Revision ID: e6f7a8b9c0d1
Revises: d4e5f6a7b8c9
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e6f7a8b9c0d1"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # These tables only held output from the legacy recommendation/weekly forecast engine.
    op.drop_table("purchase_recommendations")
    op.drop_table("demand_forecasts")

    op.create_table(
        "ai_daily_forecasts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("sku", sa.String(length=20), nullable=False),
        sa.Column("predicted_quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("units_to_review", sa.Integer(), nullable=False),
        sa.Column("probability", sa.Numeric(5, 2), nullable=True),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        sa.Column("training_origin", sa.String(length=20), nullable=False),
        sa.Column("history_origin", sa.String(length=20), nullable=False),
        sa.Column("result_type", sa.String(length=40), nullable=False),
        sa.Column("input_features", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("warning", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("forecast_date", "product_id", name="uq_ai_daily_forecast_date_product"),
    )
    op.create_index("idx_ai_daily_forecasts_date", "ai_daily_forecasts", ["forecast_date"])


def downgrade() -> None:
    op.drop_index("idx_ai_daily_forecasts_date", table_name="ai_daily_forecasts")
    op.drop_table("ai_daily_forecasts")
    op.create_table(
        "demand_forecasts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=True),
        sa.Column("predicted_quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("confidence_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("model_version", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("forecast_date", "product_id", name="uq_forecast_date_product"),
    )
    op.create_index("idx_forecasts_product_date", "demand_forecasts", ["product_id", "forecast_date"])
    op.create_table(
        "purchase_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredients.id"), nullable=True),
        sa.Column("recommended_quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pendiente"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_purchase_recommendations_status", "purchase_recommendations", ["status"])
