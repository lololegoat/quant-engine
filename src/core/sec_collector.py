"""
Module: Collecteur asynchrone de métadonnées de rapports financiers (SEC EDGAR).
Auteur: Quant-CTO-Architect
Description: Permet de traduire les Tickers boursiers en CIK (Central Index Key) 
             et d'extraire la liste de toutes les publications officielles d'une entreprise (10-K, 10-Q).
             Respecte strictement la limitation réglementaire de la SEC (10 requêtes par seconde max).
"""

import asyncio
import logging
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
    SEC_SUBMISSIONS_BASE_URL = "https://data.sec.gov/submissions/CIK{cik_padded}.json"

    def __init__(self, user_agent_email: str):
        """
        Initialise le collecteur.
        :param user_agent_email: Adresse email obligatoire à déclarer dans le User-Agent
                                  selon la politique stricte d'accès de la SEC.
        """
        if not user_agent_email or "@" not in user_agent_email:
            raise ValueError("Un User-Agent contenant une adresse email valide est obligatoire pour requêter la SEC.")
        
        # Déclaration de l'identité obligatoire du robot auprès de la SEC
        self.headers = {
            "User-Agent": f"QuantFundEngine {user_agent_email}",
            "Accept-Encoding": "gzip, deflate"
        }
        
        # La SEC applique un limiteur de débit strict : maximum 10 requêtes par seconde.
        # Par mesure de sécurité, nous le paramétrons à 9 requêtes par seconde (1 req toutes les 111ms).
        self.rate_limiter = AsyncRateLimiter(max_requests=9, time_window=1.0)
        self._ticker_to_cik_cache: Dict[str, str] = {}

    async def _fetch_ticker_mapping(self, client: httpx.AsyncClient) -> Dict[str, str]:
        """
        Télécharge et structure le dictionnaire de correspondance Ticker -> CIK.
        """
        logger.info("Mise à jour du cache de correspondance Tickers SEC -> CIK...")
        async with self.rate_limiter:
            response = await client.get(self.SEC_TICKER_MAP_URL, headers=self.headers)
            response.raise_for_status()
            
            data = response.json()
            mapping = {}
            for item in data.values():
                ticker = str(item["ticker"]).upper()
                # Le CIK doit être complété à 10 chiffres (zéro-padded) pour l'API Submission de la SEC
                cik_padded = str(item["cik_str"]).zfill(10)
                mapping[ticker] = cik_padded
            
            self._ticker_to_cik_cache = mapping
            logger.info(f"Mappeur initialisé : {len(mapping)} tickers répertoriés.")
            return mapping

    async def get_cik_for_ticker(self, ticker: str) -> Optional[str]:
        """
        Retourne le CIK formaté sur 10 caractères pour un ticker donné.
        """
        ticker_upper = ticker.upper().strip()
        if not self._ticker_to_cik_cache:
            async with httpx.AsyncClient() as client:
                await self._fetch_ticker_mapping(client)
        
        cik = self._ticker_to_cik_cache.get(ticker_upper)
        if not cik:
            logger.warning(f"Ticker {ticker_upper} non référencé dans les bases de la SEC.")
        return cik

    async def fetch_company_submissions(self, ticker: str) -> Optional[Dict[str, Any]]:
        """
        Récupère l'ensemble des métadonnées de publications (filings) d'une entreprise.
        """
        cik = await self.get_cik_for_ticker(ticker)
        if not cik:
            logger.error(f"Impossible de récupérer l'historique SEC pour {ticker} : CIK inconnu.")
            return None

        url = self.SEC_SUBMISSIONS_BASE_URL.format(cik_padded=cik)
        logger.info(f"Récupération des métadonnées SEC pour {ticker.upper()} (CIK: {cik})...")

        async with httpx.AsyncClient() as client:
            async with self.rate_limiter:
                try:
                    response = await client.get(url, headers=self.headers)
                    response.raise_for_status()
                    data = response.json()
                    logger.info(f"Données SEC de {ticker.upper()} récupérées avec succès.")
                    return data
                except httpx.HTTPStatusError as exc:
                    logger.error(f"Erreur HTTP lors du requêtage de la SEC pour {ticker} : {exc.response.status_code}")
                    return None
                except Exception as exc:
                    logger.error(f"Une erreur imprévue est survenue pour {ticker} : {str(exc)}")
                    return None


# Point d'entrée de diagnostic
if __name__ == "__main__":
    async def main():
        # Renseigne ici ton adresse professionnelle / personnelle de contact pour te déclarer auprès de la SEC
        user_email = "lorys@quantfund-infrastructure.dev"
        collector = SECEdgarCollector(user_agent_email=user_email)
        
        # Test 1 : Récupération d'un CIK
        cik_apple = await collector.get_cik_for_ticker("AAPL")
        print(f"\n[DIAGNOSTIC] Ticker : AAPL | CIK obtenu : {cik_apple}\n")
        
        # Test 2 : Récupération de l'historique des publications (filings)
        filings_data = await collector.fetch_company_submissions("AAPL")
        if filings_data:
            # Extraction du dictionnaire des dépôts récents
            recent_filings = filings_data.get("filings", {}).get("recent", {})
            form_types = recent_filings.get("form", [])
            filing_dates = recent_filings.get("filingDate", [])
            acc_nums = recent_filings.get("accessionNumber", [])
            
            print(f"--- 5 DERNIERS DÉPÔTS ENREGISTRÉS SEC POUR AAPL ---")
            for i in range(min(5, len(form_types))):
                print(f"Date : {filing_dates[i]} | Formulaire : {form_types[i]} | Numéro accession : {acc_nums[i]}")
            print(f"--------------------------------------------------")

    asyncio.run(main())
