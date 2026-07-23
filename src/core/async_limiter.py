"""
Module: Moteur de gestion des requêtes asynchrones et contrôle des limites de flux (Rate Limiting).
Auteur: Quant-CTO-Architect
Description: Implémente un limitateur de débit asynchrone hautement performant
             et simule des appels concurrents massifs pour les API financières.
"""

import asyncio
import logging
import sys
import time
from datetime import datetime
from typing import Any

from src.core.abstract_collector import BaseDataCollector, FinancialDataPayload

# Configuration fine du logging pour suivre l'ordonnancement asynchrone
logger = logging.getLogger("QuantInfra.Async")
logger.setLevel(logging.INFO)
if not logger.handlers:
    stream_handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] (%(name)s) - %(message)s"
    )
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)


class AsyncRateLimiter:
    """
    Gestionnaire de contrôle de flux asynchrone.
    Garantit qu'un nombre maximum de requêtes par seconde (RPS) n'est jamais dépassé.
    """

    def __init__(self, max_requests: int, time_window: float = 1.0):
        self.max_requests: int = max_requests
        self.time_window: float = time_window
        self.semaphore: asyncio.Semaphore = asyncio.Semaphore(max_requests)
        self.request_timestamps: list[float] = []

    async def __aenter__(self) -> "AsyncRateLimiter":
        await self.semaphore.acquire()
        current_time = time.time()

        # Nettoyage des timestamps en dehors de la fenêtre temporelle actuelle
        self.request_timestamps = [
            t for t in self.request_timestamps if current_time - t < self.time_window
        ]

        if len(self.request_timestamps) >= self.max_requests:
            # Calcul du temps d'attente requis pour libérer un emplacement dans la fenêtre
            sleep_time = self.time_window - (current_time - self.request_timestamps[0])
            if sleep_time > 0:
                logger.warning(
                    f"[RateLimiter] Limite atteinte. Pause forcée de {sleep_time:.3f}s pour respecter le quota."
                )
                await asyncio.sleep(sleep_time)

        self.request_timestamps.append(time.time())
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        self.semaphore.release()


class AsyncMarketDataCollector(BaseDataCollector):
    """
    Évolution asynchrone du collecteur de données.
    Démontre la capacité d'ingestion parallèle couplée au Rate Limiter.
    """

    def __init__(
        self, name: str, config: dict[str, Any], rate_limiter: AsyncRateLimiter
    ):
        super().__init__(name, config)
        self.rate_limiter: AsyncRateLimiter = rate_limiter

    def connect(self) -> bool:
        """Méthode synchrone requise par l'interface parente."""
        logger.info(f"[{self.name}] Initialisation de la session réseau globale.")
        self.is_connected = True
        return True

    def fetch_data(
        self, ticker: str, start_date: datetime, end_date: datetime
    ) -> list[FinancialDataPayload]:
        """Implémentation synchrone obligatoire pour satisfaire la classe BaseDataCollector."""
        raise NotImplementedError(
            "Utilisez la méthode asynchrone 'fetch_data_async' pour ce collecteur."
        )

    async def fetch_data_async(
        self, ticker: str, delay_simulation: float = 0.2
    ) -> list[FinancialDataPayload]:
        """
        Version asynchrone et protégée de l'extraction de données financières.
        """
        if not self.is_connected:
            raise ConnectionError(
                f"[{self.name}] Erreur : Le collecteur doit être connecté via .connect()"
            )

        # Utilisation du gestionnaire de contexte asynchrone pour appliquer le Rate Limiting
        async with self.rate_limiter:
            logger.info(f"[{self.name}] >>> DÉBUT de la requête pour {ticker}")

            # Simulation de la latence réseau de l'API distante (ex: yfinance ou SEC)
            await asyncio.sleep(delay_simulation)

            simulated_metrics = {
                "open": 200.0,
                "high": 205.0,
                "low": 198.5,
                "close": 202.3,
                "volume": 1200000,
            }
            payload = FinancialDataPayload(
                ticker=ticker,
                timestamp=datetime.now(),
                data_type="OHLCV_ASYNC",
                metrics=simulated_metrics,
            )

            logger.info(f"[{self.name}] <<< FIN de la requête pour {ticker}")
            return [payload]

    def disconnect(self) -> None:
        logger.info(f"[{self.name}] Fermeture asynchrone des pools de connexion.")
        self.is_connected = False


async def main():
    logger.info("--- DÉMARRAGE DU TEST TECHNIQUE D'INGESTION ASYNCHRONE ---")

    # Configuration stricte : maximum 2 requêtes par seconde pour simuler une API restrictive
    limiter = AsyncRateLimiter(max_requests=2, time_window=1.0)

    collector = AsyncMarketDataCollector(
        name="ALPHA_VANTAGE_ASYNC", config={"timeout": 15}, rate_limiter=limiter
    )

    collector.connect()

    # Univers d'actifs à collecter simultanément
    tickers = ["AAPL", "MSFT", "NVDA", "AMD", "GOOG", "TSLA", "META"]

    start_time = time.time()

    try:
        # Création de la liste de tâches asynchrones exécutées en parallèle
        tasks = [
            collector.fetch_data_async(ticker=t, delay_simulation=0.1) for t in tickers
        ]

        # Exécution concurrente de toutes les tâches via l'Event Loop
        logger.info(f"Lancement de {len(tickers)} requêtes d'actifs en parallèle...")
        all_results: list[list[FinancialDataPayload]] = await asyncio.gather(*tasks)

        # Traitement des résultats cumulés
        total_payloads = sum(len(res) for res in all_results)
        logger.info(f"Collecte achevée. Total de payloads générés : {total_payloads}")

    finally:
        collector.disconnect()

    execution_duration = time.time() - start_time
    logger.info(f"Temps total d'exécution : {execution_duration:.2f} secondes.")
    logger.info("--- FIN DU TEST TECHNIQUE : CONTRÔLE CONCURRENT VALIDÉ ---")


if __name__ == "__main__":
    # Point d'entrée d'exécution de la boucle d'événements asynchrones
    asyncio.run(main())
