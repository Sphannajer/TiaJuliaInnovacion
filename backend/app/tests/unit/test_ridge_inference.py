from datetime import date, timedelta

import pytest

from app.infrastructure.ml.inferencia import CONTRACT, CATS, load_artifact, predecir


def _input(sku: str, target: date | None = None):
    target = target or date(2026, 11, 28)
    days = [target - timedelta(days=offset) for offset in range(7, 0, -1)]
    return {
        "producto_id": sku,
        "fecha_objetivo": target.isoformat(),
        "origen_historial": "real",
        "historial_7d": [{"fecha": day.isoformat(), "cantidad": 3} for day in days],
    }


def test_artifact_hash_matches_contract():
    model, metadata = load_artifact()
    assert model is not None
    assert metadata["sha256"] == CONTRACT["modelo"]["sha256"]


@pytest.mark.parametrize("sku", sorted(CATS))
def test_all_supported_skus_return_valid_daily_estimate(sku):
    result = predecir(_input(sku))
    assert result["producto_id"] == sku
    assert result["cantidad_prevista"] >= 0
    assert result["unidades_a_revisar"] >= 0
    assert result["probabilidad"] is None
    assert result["origen_entrenamiento"] == "simulado"
    assert result["origen_historial"] == "real"


def test_rejects_history_with_missing_day():
    data = _input(sorted(CATS)[0])
    data["historial_7d"].pop()
    with pytest.raises(ValueError, match="siete días"):
        predecir(data)
