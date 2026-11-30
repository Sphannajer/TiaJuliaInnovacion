"""Predicción diaria de demanda mediante el artefacto Ridge preentrenado."""

from datetime import datetime, time, timedelta
import logging
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timezone import now_lima
from app.infrastructure.db.models import (
    AIDailyForecastModel,
    CategoryModel,
    OrderDetailModel,
    OrderModel,
    ProductModel,
)
from app.infrastructure.ml.inferencia import CONTRACT, predecir

logger = logging.getLogger("tia_julia.ml")


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(char for char in decomposed if not unicodedata.combining(char)).split())


CATALOG = {
    (_normalize(item["producto"]), _normalize(item["categoria"])): item["producto_id"]
    for item in CONTRACT["catalogo"]
}


def _serialize(row: AIDailyForecastModel) -> dict:
    return {
        "id": row.id,
        "product_id": row.product_id,
        "product_name": row.product.name if row.product else None,
        "sku": row.sku,
        "fecha_objetivo": row.forecast_date.isoformat(),
        "cantidad_prevista": float(row.predicted_quantity),
        "unidades_a_revisar": row.units_to_review,
        "probabilidad": None,
        "tipo_resultado": row.result_type,
        "origen_entrenamiento": row.training_origin,
        "origen_historial": row.history_origin,
        "modelo_version": row.model_version,
        "entrada_features": row.input_features,
        "advertencia": row.warning,
    }


def list_daily_forecasts(db: Session, target_day=None) -> dict:
    target = target_day or now_lima().date()
    rows = list(
        db.scalars(
            select(AIDailyForecastModel)
            .where(AIDailyForecastModel.forecast_date == target)
            .order_by(AIDailyForecastModel.product_id)
        ).all()
    )
    metadata_version = CONTRACT["modelo"]["version"]
    return {
        "status": "ok" if rows else "insufficient_data",
        "fecha_objetivo": target.isoformat(),
        "modelo_version": rows[0].model_version if rows else metadata_version,
        "items": [_serialize(row) for row in rows],
        "omitted": [],
        "message": (
            "Predicción diaria disponible. Estimación no vinculante; revisar inventario manualmente."
            if rows
            else "Todavía no se ha generado una predicción diaria para esta fecha."
        ),
    }


def forecast_daily(db: Session, target_day=None) -> dict:
    """Inferencia para hoy a partir de los siete días completos anteriores.

    Los días sin ninguna orden pagada se consideran historial incompleto: no se
    imputan ceros ni se inventan observaciones. Los ceros por producto sí son
    válidos cuando hubo ventas en el negocio pero ese SKU no se vendió.
    """
    now = now_lima()
    target = target_day or now.date()
    days = [target - timedelta(days=offset) for offset in range(7, 0, -1)]
    start = datetime.combine(days[0], time.min, tzinfo=now.tzinfo)
    end = datetime.combine(target, time.min, tzinfo=now.tzinfo)
    local_business_date = func.date(func.timezone("America/Lima", OrderModel.created_at))

    recorded_days = set(
        db.scalars(
            select(local_business_date)
            .where(OrderModel.status == "pagado")
            .where(OrderModel.created_at >= start)
            .where(OrderModel.created_at < end)
            .distinct()
        ).all()
    )
    response = {
        "status": "insufficient_data",
        "fecha_objetivo": target.isoformat(),
        "modelo_version": CONTRACT["modelo"]["version"],
        "items": [],
        "omitted": [],
        "message": (
            "Se requieren siete días completos con ventas registradas. "
            "Los días sin registros no se imputan."
        ),
    }
    if not set(days).issubset(recorded_days):
        logger.info("ridge_daily insufficient_history target=%s recorded_days=%s", target, len(recorded_days))
        return response

    products = db.execute(
        select(ProductModel.id, ProductModel.name, CategoryModel.name)
        .outerjoin(CategoryModel, CategoryModel.id == ProductModel.category_id)
        .where(ProductModel.is_active.is_(True))
        .order_by(ProductModel.id)
    ).all()
    sales_rows = db.execute(
        select(
            OrderDetailModel.product_id,
            local_business_date,
            func.sum(OrderDetailModel.quantity),
        )
        .join(OrderModel, OrderDetailModel.order_id == OrderModel.id)
        .where(OrderModel.status == "pagado")
        .where(OrderModel.created_at >= start)
        .where(OrderModel.created_at < end)
        .group_by(OrderDetailModel.product_id, local_business_date)
    ).all()
    quantities = {(product_id, day): quantity for product_id, day, quantity in sales_rows}

    for product_id, product_name, category_name in products:
        sku = CATALOG.get((_normalize(product_name), _normalize(category_name or "")))
        if sku is None:
            response["omitted"].append({"product_name": product_name, "reason": "Producto sin SKU admitido por el modelo"})
            continue

        daily_quantities = [quantities.get((product_id, day), 0) for day in days]
        if any(int(value) != value for value in daily_quantities):
            response["omitted"].append({"product_name": product_name, "reason": "Cantidad diaria no entera"})
            continue

        history = [
            {"fecha": day.isoformat(), "cantidad": int(quantity)}
            for day, quantity in zip(days, daily_quantities)
        ]
        try:
            prediction = predecir(
                {
                    "producto_id": sku,
                    "fecha_objetivo": target.isoformat(),
                    "origen_historial": "real",
                    "historial_7d": history,
                }
            )
        except ValueError as exc:
            response["omitted"].append({"product_name": product_name, "reason": str(exc)})
            continue

        row = db.scalars(
            select(AIDailyForecastModel)
            .where(AIDailyForecastModel.forecast_date == target)
            .where(AIDailyForecastModel.product_id == product_id)
        ).first()
        values = {
            "sku": sku,
            "predicted_quantity": prediction["cantidad_prevista"],
            "units_to_review": prediction["unidades_a_revisar"],
            "probability": None,
            "model_version": prediction["modelo_version"],
            "training_origin": prediction["origen_entrenamiento"],
            "history_origin": prediction["origen_historial"],
            "result_type": prediction["tipo_resultado"],
            "input_features": prediction["entrada_features"],
            "warning": prediction["advertencia"],
        }
        if row is None:
            row = AIDailyForecastModel(forecast_date=target, product_id=product_id, **values)
            db.add(row)
        else:
            for key, value in values.items():
                setattr(row, key, value)
        db.flush()
        response["items"].append({**prediction, "id": row.id, "product_id": product_id, "product_name": product_name})
        logger.info(
            "ridge_daily inference product_id=%s sku=%s target=%s model=%s quantity=%s history_origin=real",
            product_id,
            sku,
            target,
            prediction["modelo_version"],
            prediction["cantidad_prevista"],
        )

    db.commit()
    if response["items"]:
        response["status"] = "ok"
        response["message"] = (
            "Predicción diaria calculada. El modelo fue entrenado con datos simulados; "
            "el historial consultado es real. La estimación no genera compras automáticas."
        )
    else:
        response["message"] = "No hay productos compatibles con el modelo e historial válido."
    return response
