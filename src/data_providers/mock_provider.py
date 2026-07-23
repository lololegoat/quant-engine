from datetime import datetime, timedelta
from typing import Any

import numpy as np

from src.data_providers.interfaces import BaseDataProvider


class MockDataProvider(BaseDataProvider):
    """
    Fournisseur de données factice (Mock) utilisé pour le développement local,
    les environnements hors-ligne et la validation déterministe des algorithmes.
    """

    def __init__(self, seed: int = 42) -> None:
        """
        Initialise le mock avec un générateur pseudo-aléatoire fixé pour la reproductibilité.
        """
        self.rng = np.random.default_rng(seed)

    def get_historical_prices(
        self,
        ticker: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "1d",
    ) -> list[dict[str, Any]]:
        """
        Génère une marche aléatoire (Geometric Brownian Motion simplifiée) pour simuler
        des bougies financières réalistes sans faire d'appels réseau.
        """
        prices: list[dict[str, Any]] = []
        current_date = start_date
        current_close = 100.0  # Prix de départ arbitraire

        # Détermination du pas de temps quotidien
        while current_date <= end_date:
            # Évite les week-ends pour simuler le calendrier réel des marchés actions
            if current_date.weekday() < 5:
                # Évolution du prix : rendement log-normalisé
                pct_change = self.rng.normal(loc=0.0002, scale=0.015)
                new_close = current_close * (1 + pct_change)

                # Reconstitution d'une bougie OHLCV réaliste
                open_price = current_close
                close_price = new_close
                high_price = max(open_price, close_price) * (
                    1 + self.rng.uniform(0, 0.005)
                )
                low_price = min(open_price, close_price) * (
                    1 - self.rng.uniform(0, 0.005)
                )
                volume = int(self.rng.lognormal(mean=13, sigma=0.8))

                prices.append(
                    {
                        "timestamp": current_date,
                        "open": round(open_price, 2),
                        "high": round(high_price, 2),
                        "low": round(low_price, 2),
                        "close": round(close_price, 2),
                        "volume": volume,
                    }
                )
                current_close = new_close

            current_date += timedelta(days=1)

        return prices

    def get_company_fundamentals(self, ticker: str) -> dict[str, Any]:
        """
        Retourne des métriques d'évaluation statiques déterministes.
        """
        # Génère des fondamentaux basés sur le hash du ticker pour rester constant par ticker
        ticker_seed = sum(ord(char) for char in ticker)
        local_rng = np.random.default_rng(ticker_seed)

        return {
            "ticker": ticker,
            "market_cap": int(local_rng.uniform(1e10, 2e12)),
            "pe_ratio": round(local_rng.uniform(10.0, 35.0), 2),
            "roic": round(local_rng.uniform(0.05, 0.28), 4),
            "debt_to_equity": round(local_rng.uniform(0.1, 1.5), 2),
        }
