"""Puertos de dominio para detección de anomalías."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class AnomalyFound:
    detected_date: date
    anomaly_type: str
    description: str
    expected_value: Decimal
    actual_value: Decimal


class AnomalyDetectorPort(ABC):
    @abstractmethod
    def train(self) -> dict: ...

    @abstractmethod
    def detect(self) -> list[AnomalyFound]: ...
