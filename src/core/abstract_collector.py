"""
Module: Architecture abstraite d'ingestion et de collecte de données financières.
Auteur: Quant-CTO-Architect
Description: Définit les classes de base abstraites et les structures de données
             typées requises pour standardiser l'acquisition de données au sein du fonds.
"""

import logging
import sys
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

# Configuration centralisée du logging pour le cœur de l'application
logger = logging.getLogger("QuantInfra.Core")
logger.setLevel(logging.INFO)
if not logger.handlers:
    stream_handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] (%(name)s) - %(message)s"
    )
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)


class FinancialDataPayload:
    """
    Data Transfer Object (DTO) standardisé encapsulant un point de donnée financière.
    Garantit que la donnée transmise à la base de données possède une structure immuable.
    """

    def __init__(
        self, ticker: str, timestamp: datetime, data_type: str, metrics: dict[str, Any]
    ):
        self.ticker: str = ticker.upper()
        self.timestamp: datetime = timestamp
        self.data_type: str = (
            data_type  # Ex: "OHLCV", "BALANCE_SHEET", "INSIDER_TRADING"
        )
        self.metrics: dict[str, Any] = metrics

    def __repr__(self) -> str:
        return f"<FinancialDataPayload {self.ticker} | {self.data_type} | {self.timestamp.strftime('%Y-%m-%d')}>"


class BaseDataCollector(ABC):
    """
    Classe de Base Abstraite (Interface) agissant comme un contrat strict
    pour tous les collecteurs, scrapers et connecteurs d'API du projet.
    """

    def __init__(self, name: str, config: dict[str, Any]):
        self.name: str = name
        self.config: dict[str, Any] = config
        self.is_connected: bool = False
        logger.info(f"Initialisation du collecteur de données : [{self.name}]")

    @abstractmethod
    def connect(self) -> bool:
        """
        Établit la connexion avec la source de données (API, Session HTTP, etc.).
        Must be implemented by subclasses.
        """

    @abstractmethod
    def fetch_data(
        self, ticker: str, start_date: datetime, end_date: datetime
    ) -> list[FinancialDataPayload]:
        """
        Récupère les données financières brutes de la source et les transforme en payloads standardisés.
        Must be implemented by subclasses.
        """

    @abstractmethod
    def disconnect(self) -> None:
        """
        Ferme proprement les sockets réseau ou les sessions API ouvertes.
        Must be implemented by subclasses.
        """


class MockMarketDataCollector(BaseDataCollector):
    """
    Implémentation concrète de démonstration (Mock) simulant un flux de marché standard.
    Permet de valider la conformité de l'architecture POO et du typage.
    """

    def connect(self) -> bool:
        logger.info(f"[{self.name}] Connexion simulée réussie aux serveurs distants.")
        self.is_connected = True
        return True

    def fetch_data(
        self, ticker: str, start_date: datetime, end_date: datetime
    ) -> list[FinancialDataPayload]:
        if not self.is_connected:
            logger.error(
                f"[{self.name}] Erreur d'exécution : Impossible de collecter sans connexion active."
            )
            raise ConnectionError(
                f"Le collecteur {self.name} doit être connecté au réseau."
            )

        logger.info(
            f"[{self.name}] Extraction des données demandée pour {ticker} du {start_date.date()} au {end_date.date()}"
        )

        # Simulation d'un payload boursier conforme (OHLCV)
        simulated_metrics = {
            "open": 150.25,
            "high": 152.00,
            "low": 149.50,
            "close": 151.10,
            "volume": 4500000,
        }

        payload = FinancialDataPayload(
            ticker=ticker,
            timestamp=datetime.now(),
            data_type="OHLCV",
            metrics=simulated_metrics,
        )

        return [payload]

    def disconnect(self) -> None:
        logger.info(f"[{self.name}] Déconnexion et fermeture des sessions système.")
        self.is_connected = False


if __name__ == "__main__":
    logger.info("--- DÉMARRAGE DU TEST TECHNIQUE D'ARCHITECTURE POO ---")

    # Instance de notre configuration fictive
    infra_config = {"api_timeout": 30, "retry_count": 3}

    # Instanciation de notre classe concrète typée
    collector: BaseDataCollector = MockMarketDataCollector(
        name="YFINANCE_CORE_MOCK", config=infra_config
    )

    # Cycle de vie de la collecte
    collector.connect()

    try:
        results: list[FinancialDataPayload] = collector.fetch_data(
            ticker="AAPL",
            start_date=datetime(2026, 1, 1),
            end_date=datetime(2026, 6, 1),
        )
        for data in results:
            logger.info(f"Objet standardisé reçu : {data}")
            logger.info(f"Données de métriques associées : {data.metrics}")
    finally:
        collector.disconnect()

    logger.info("--- FIN DU TEST TECHNIQUE : CONTRAT DE POO VALIDÉ ---")
