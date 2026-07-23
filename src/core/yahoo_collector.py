"""
Module: Collecteur asynchrone de prix historiques OHLCV (Yahoo Finance).
Auteur: Quant-CTO-Architect
Description: Interroge directement l'endpoint v8/chart de Yahoo Finance de manière
             asynchrone avec gestion des limites de débit et normalisation des flux.
"""

import asyncio
from datetime import datetime

import httpx

from src.core.abstract_collector import FinancialDataPayload
from src.core.async_limiter import AsyncRateLimiter
from src.utils.logger_config import setup_global_logging

# Initialisation du logger centralisé
logger = setup_global_logging()


class YahooFinanceCollector:
    """
    Client asynchrone hautes performances pour l'API non documentée de Yahoo Finance.
    """

    BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"

    def __init__(self):
        # Limite prudente pour Yahoo Finance : max 5 requêtes par seconde
        self.rate_limiter = AsyncRateLimiter(max_requests=5, time_window=1.0)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
        }

    async def fetch_ohlcv(
        self, ticker: str, interval: str = "1d", period: str = "1mo"
    ) -> list[FinancialDataPayload]:
        """
        Récupère l'historique de prix OHLCV pour un actif donné.
        :param ticker: Symbole boursier de l'actif (ex: 'AAPL').
        :param interval: Granularité des données ('1d', '1wk', '1mo').
        :param period: Plage de temps ('1mo', '3mo', '1y', '5y', 'max').
        :return: Liste d'objets FinancialDataPayload normalisés.
        """
        url = self.BASE_URL.format(ticker=ticker.upper())
        params = {"range": period, "interval": interval, "includePrePost": "false"}

        payloads: list[FinancialDataPayload] = []
        logger.info(
            f"Requête OHLCV asynchrone pour {ticker.upper()} (période: {period}, intervalle: {interval})..."
        )

        async with httpx.AsyncClient() as client:
            async with self.rate_limiter:
                try:
                    response = await client.get(
                        url, headers=self.headers, params=params, timeout=10.0
                    )
                    response.raise_for_status()
                    data = response.json()

                    # Navigation sécurisée dans l'arbre JSON de Yahoo Finance
                    chart_result = data.get("chart", {}).get("result")
                    if not chart_result:
                        logger.error(
                            f"Structure de réponse invalide ou aucun résultat pour {ticker}"
                        )
                        return []

                    result_node = chart_result[0]
                    timestamps = result_node.get("timestamp", [])
                    indicators = result_node.get("indicators", {}).get("quote", [{}])[0]
                    adj_close_list = (
                        result_node.get("indicators", {})
                        .get("adjclose", [{}])[0]
                        .get("adjclose", [])
                    )

                    # Extraction des colonnes OHLCV individuelles
                    opens = indicators.get("open", [])
                    highs = indicators.get("high", [])
                    lows = indicators.get("low", [])
                    closes = indicators.get("close", [])
                    volumes = indicators.get("volume", [])

                    for idx, ts in enumerate(timestamps):
                        # Gestion des valeurs nulles/manquantes parfois renvoyées par Yahoo Finance
                        if (
                            opens[idx] is None
                            or closes[idx] is None
                            or adj_close_list[idx] is None
                        ):
                            continue

                        date_obj = datetime.fromtimestamp(ts)

                        # Assemblage du dictionnaire de métadonnées de prix
                        metrics = {
                            "open": float(opens[idx]),
                            "high": float(highs[idx]),
                            "low": float(lows[idx]),
                            "close": float(closes[idx]),
                            "adj_close": float(adj_close_list[idx]),
                            "volume": int(volumes[idx]),
                        }

                        payload = FinancialDataPayload(
                            ticker=ticker.upper(),
                            timestamp=date_obj,
                            data_type="OHLCV",
                            metrics=metrics,
                        )
                        payloads.append(payload)

                    logger.info(
                        f"{len(payloads)} enregistrements OHLCV récupérés pour {ticker.upper()}."
                    )
                    return payloads

                except httpx.HTTPStatusError as exc:
                    logger.error(
                        f"Erreur HTTP lors du téléchargement de {ticker} : {exc.response.status_code}"
                    )
                except Exception as exc:
                    logger.error(
                        f"Échec critique de la récupération des prix de {ticker} : {exc!s}"
                    )

        return []


if __name__ == "__main__":

    async def main():
        collector = YahooFinanceCollector()

        # Récupération asynchrone des prix d'Apple sur le mois écoulé
        payloads = await collector.fetch_ohlcv("AAPL", interval="1d", period="1mo")

        print("\n--- DIAGNOSTIC DE VALIDATION YAHOO FINANCE COLECTOR ---")
        if payloads:
            print(f"Total bougies récupérées : {len(payloads)}")
            last_candle = payloads[-1]
            print(f"Dernière date : {last_candle.timestamp.strftime('%Y-%m-%d')}")
            print("Détails de la clôture la plus récente :")
            for metric, val in last_candle.metrics.items():
                print(f"  * {metric}: {val}")
        else:
            print("Aucune donnée récupérée.")
        print("-------------------------------------------------------\n")

    asyncio.run(main())
