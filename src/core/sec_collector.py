"""
Module: Collecteur asynchrone haute performance pour l'API SEC EDGAR.
Auteur: Quant-CTO-Architect
Description: Gère les requêtes vers la SEC, le cache des CIK et le téléchargement
             des paquets de données XBRL massifs (Company Facts).
"""

import asyncio
from typing import Any

import httpx

from src.utils.logger_config import setup_global_logging

logger = setup_global_logging()


class SECEdgarCollector:
    """
    Collecteur asynchrone standardisé respectant les limites de requêtes de la SEC (10 req/s).
    """

    SEC_SUBMISSIONS_BASE_URL = "https://data.sec.gov/submissions/CIK{cik_padded}.json"
    SEC_COMPANY_FACTS_BASE_URL = (
        "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json"
    )
    SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"

    def __init__(self):
        # User-Agent obligatoire sous peine de bannissement par la SEC
        self.headers = {
            "User-Agent": "QuantFund lorys@dev.local",
            "Accept-Encoding": "gzip, deflate",
        }
        # Limiteur de débit (10 requêtes max par seconde pour l'API SEC)
        self.rate_limiter = asyncio.Semaphore(10)
        self._ticker_to_cik_cache: dict[str, str] = {}

    async def _initialize_ticker_cache(self) -> bool:
        """
        Télécharge et initialise la correspondance Ticker -> CIK de la SEC.
        """
        if self._ticker_to_cik_cache:
            return True

        logger.info("Mise à jour du cache de correspondance Ticker -> CIK...")
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    self.SEC_TICKER_MAP_URL, headers=self.headers
                )
                response.raise_for_status()
                data = response.json()

                for item in data.values():
                    ticker = str(item["ticker"]).upper()
                    cik_padded = str(item["cik_str"]).zfill(10)
                    self._ticker_to_cik_cache[ticker] = cik_padded

                logger.info(
                    f"Cache SEC initialisé ({len(self._ticker_to_cik_cache)} tickers)."
                )
                return True
            except Exception as e:
                logger.error(
                    f"Échec de l'initialisation du référentiel CIK SEC : {e!s}"
                )
                return False

    async def get_cik_for_ticker(self, ticker: str) -> str | None:
        """
        Résout le CIK normalisé à partir d'un ticker.
        """
        await self._initialize_ticker_cache()
        return self._ticker_to_cik_cache.get(ticker.upper())

    async def fetch_company_submissions(self, ticker: str) -> dict[str, Any] | None:
        """
        Télécharge les métadonnées globales de soumission (identités, adresses).
        """
        cik = await self.get_cik_for_ticker(ticker)
        if not cik:
            logger.error(f"Impossible de récupérer le CIK de {ticker}.")
            return None

        url = self.SEC_SUBMISSIONS_BASE_URL.format(cik_padded=cik)
        async with httpx.AsyncClient() as client, self.rate_limiter:
            try:
                response = await client.get(url, headers=self.headers)
                response.raise_for_status()
                return response.json()
            except Exception as e:
                logger.error(f"Erreur Submissions pour {ticker} : {e!s}")
                return None

    async def fetch_company_facts(self, ticker: str) -> dict[str, Any] | None:
        """
        Télécharge les Company Facts XBRL de la SEC contenant les états financiers réels.
        """
        cik = await self.get_cik_for_ticker(ticker)
        if cik is None:
            logger.error(f"Impossible de récupérer le CIK de {ticker}.")
            return None

        url = self.SEC_COMPANY_FACTS_BASE_URL.format(cik_padded=cik)
        logger.info(f"Téléchargement des Company Facts SEC pour {ticker.upper()}...")

        async with httpx.AsyncClient() as client:
            async with self.rate_limiter:
                try:
                    response = await client.get(url, headers=self.headers)
                    response.raise_for_status()
                    logger.info(
                        f"Company Facts récupérés avec succès pour {ticker.upper()}."
                    )
                    return response.json()
                except httpx.HTTPStatusError as exc:
                    logger.error(
                        f"Erreur HTTP SEC ({exc.response.status_code}) pour {ticker}."
                    )
                    return None
                except Exception as exc:
                    logger.error(
                        f"Erreur inattendue lors de la récupération des faits de {ticker} : {exc}"
                    )
                    return None


if __name__ == "__main__":

    async def main():
        collector = SECEdgarCollector()
        facts = await collector.fetch_company_facts("AAPL")
        if facts and "facts" in facts:
            print(
                "\n[VÉRIFICATION] Succès ! La clé 'facts' est bien présente à la racine du JSON."
            )
            print(f"Clés disponibles : {list(facts.keys())}\n")
        else:
            print("\n[ERREUR] La clé 'facts' manque toujours.")

    asyncio.run(main())
