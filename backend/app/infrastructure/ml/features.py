"""Feature engineering exclusivo para detección de anomalías de ventas."""

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.infrastructure.db.models import OrderModel


def daily_sales_totals(db: Session) -> pd.DataFrame:
    """Total diario, órdenes pagadas y ticket promedio."""
    stmt = (
        select(
            func.date(OrderModel.created_at).label("day"),
            func.sum(OrderModel.total_amount).label("sales_total"),
            func.count(OrderModel.id).label("orders_count"),
        )
        .where(OrderModel.status == "pagado")
        .group_by(func.date(OrderModel.created_at))
        .order_by(func.date(OrderModel.created_at))
    )
    rows = db.execute(stmt).all()
    frame = pd.DataFrame(rows, columns=["day", "sales_total", "orders_count"])
    if frame.empty:
        return frame
    frame["day"] = pd.to_datetime(frame["day"])
    frame["sales_total"] = frame["sales_total"].astype(float)
    frame["orders_count"] = frame["orders_count"].astype(int)
    frame["average_ticket"] = frame["sales_total"] / frame["orders_count"].replace(0, pd.NA)
    frame["average_ticket"] = frame["average_ticket"].fillna(0.0).astype(float)
    return frame


def add_sales_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Features temporales para Isolation Forest sobre ventas diarias."""
    frame = frame.sort_values("day").copy()
    day_index = frame["day"].dt.dayofweek
    frame["day_of_week"] = day_index
    frame["rolling_mean_7"] = frame["sales_total"].shift(1).rolling(7, min_periods=1).mean()
    frame["relative_deviation"] = 0.0
    mask = frame["rolling_mean_7"].notna() & (frame["rolling_mean_7"] > 0)
    frame.loc[mask, "relative_deviation"] = (
        (frame.loc[mask, "sales_total"] - frame.loc[mask, "rolling_mean_7"])
        / frame.loc[mask, "rolling_mean_7"]
    )
    return frame


def daily_by_dow_baseline(sales_frame: pd.DataFrame) -> pd.DataFrame:
    """Promedio histórico de ventas por día de semana."""
    if sales_frame.empty:
        return pd.DataFrame(columns=["day_of_week", "mean_total"])
    frame = sales_frame.copy()
    frame["day_of_week"] = frame["day"].dt.dayofweek
    return frame.groupby("day_of_week")["sales_total"].mean().reset_index()
