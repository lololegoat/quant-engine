"""
Module: Collecteur asynchrone de métadonnées de rapports financiers (SEC EDGAR).
Auteur: Quant-CTO-Architect
Description: Permet de traduire les Tickers boursiers en CIK (Central Index Key)
             et d'extraire la liste de toutes les publications officielles d'une entreprise (10-K, 10-Q).
             Respecte strictement la limitation réglementaire de la SEC (10 requêtes par seconde max).
"""

import asyncio
from typing import Dict, Any, Optional

import httpx

from src.core.async_limiter import AsyncRateLimiter
from src.utils.logger_config import setup_global_logging

# Initialisation du logger
logger = setup_global_logging()


class SECEdgarCollector:
    """
    Client asynchrone d'interaction avec les API de la SEC EDGAR.
    """

    SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
    SEC_SUBMISSIONS_BASE_URL = (
        "https://data.sec.gov/submissions/CIK{cik_padded}.json"
    )

    def __init__(
        self,
        user_agent_email: str = "lorys.sirot@gmail.com"
    ):
        """
        Initialise le collecteur.

        Args:
            user_agent_email: Adresse email utilisée dans le User-Agent
                              conformément aux recommandations de la SEC.
        """

        if not user_agent_email or "@" not in user_agent_email:
            raise ValueError(
                "Un User-Agent contenant une adresse email valide est obligatoire."
            )

        self.user_agent_email = user_agent_email

        self.headers = {
            "User-Agent": f"QuantFundEngine {self.user_agent_email}",
            "Accept-Encoding": "gzip, deflate",
        }

        # Maximum recommandé : 10 requêtes/sec.
        # On reste volontairement à 9.
        self.rate_limiter = AsyncRateLimiter(
            max_requests=9,
            time_window=1.0,
        )

        self._ticker_to_cik_cache: Dict[str, str] = {}

    async def _fetch_ticker_mapping(
        self,
        client: httpx.AsyncClient
    ) -> Dict[str, str]:
        """
        Télécharge et structure le dictionnaire Ticker -> CIK.
        """

        logger.info(
            "Mise à jour du cache de correspondance Ticker -> CIK..."
        )

        async with self.rate_limiter:

            response = await client.get(
                self.SEC_TICKER_MAP_URL,
                headers=self.headers,
            )

            response.raise_for_status()

            data = response.json()

            mapping = {}

            for item in data.values():
                ticker = str(item["ticker"]).upper()
                cik = str(item["cik_str"]).zfill(10)

                mapping[ticker] = cik

            self._ticker_to_cik_cache = mapping

            logger.info(
                f"Cache SEC initialisé ({len(mapping)} tickers)."
            )

            return mapping

    async def get_cik_for_ticker(
        self,
        ticker: str
    ) -> Optional[str]:
        """
        Retourne le CIK sur 10 caractères associé à un ticker.
        """

        ticker = ticker.upper().strip()

        if not self._ticker_to_cik_cache:
            async with httpx.AsyncClient() as client:
                await self._fetch_ticker_mapping(client)

        cik = self._ticker_to_cik_cache.get(ticker)

        if cik is None:
            logger.warning(
                f"Ticker {ticker} introuvable dans les données SEC."
            )

        return cik

    async def fetch_company_submissions(
        self,
        ticker: str
    ) -> Optional[Dict[str, Any]]:
        """
        Télécharge les métadonnées SEC (submissions) d'une société.
        """

        cik = await self.get_cik_for_ticker(ticker)

        if cik is None:
            logger.error(
                f"Impossible de récupérer le CIK de {ticker}."
            )
            return None

        url = self.SEC_SUBMISSIONS_BASE_URL.format(
            cik_padded=cik
        )

        logger.info(
            f"Téléchargement des données SEC pour {ticker.upper()}..."
        )

        async with httpx.AsyncClient() as client:

            async with self.rate_limiter:

                try:

                    response = await client.get(
                        url,
                        headers=self.headers,
                    )

                    response.raise_for_status()

                    logger.info(
                        f"Données SEC récupérées pour {ticker.upper()}."
                    )

                    return response.json()

                except httpx.HTTPStatusError as exc:

                    logger.error(
                        f"Erreur HTTP SEC ({exc.response.status_code}) "
                        f"pour {ticker}."
                    )

                    return None

                except Exception as exc:

                    logger.error(
                        f"Erreur inattendue pour {ticker} : {exc}"
                    )

                    return None

    async def fetch_company_facts(
        self,
        ticker: str
    ) -> Optional[Dict[str, Any]]:
        """
        Alias de compatibilité avec le pipeline ETL.

        Le pipeline appelle fetch_company_facts(), cette méthode
        redirige donc simplement vers fetch_company_submissions().
        """

        return await self.fetch_company_submissions(ticker)


# ==========================================================
# Diagnostic
# ==========================================================

if __name__ == "__main__":

    async def main():

        collector = SECEdgarCollector()

        cik = await collector.get_cik_for_ticker("AAPL")

        print(f"\nCIK Apple : {cik}\n")

        filings = await collector.fetch_company_facts("AAPL")

        if filings:

            recent = filings.get(
                "filings",
                {}
            ).get(
                "recent",
                {}
            )

            forms = recent.get("form", [])
            dates = recent.get("filingDate", [])
            accessions = recent.get("accessionNumber", [])

            print("===== 5 derniers filings =====")

            for i in range(min(5, len(forms))):

                print(
                    f"{dates[i]} | "
                    f"{forms[i]} | "
                    f"{accessions[i]}"
                )

    asyncio.run(main())