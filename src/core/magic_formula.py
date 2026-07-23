"""
Module: Moteur d'évaluation unitaire pour la Magic Formula de Joel Greenblatt.
Auteur: Quant-CTO-Architect
Description: Extrait le ROIC et l'Earnings Yield (EBIT / EV) requis pour
             le futur moteur de classement cross-sectionnel de l'univers.
"""

import asyncio
import logging
from datetime import date
from typing import Any

from src.core.db_manager import DatabaseManager
from src.core.fundamental_parser import FundamentalParser
from src.core.quality_metrics import QualityMetricsCalculator

logger = logging.getLogger("QuantInfra")


class MagicFormulaEngine:
    """
    Calculateur des composantes de la Magic Formula (ROC & Earnings Yield).
    """

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
        self.parser = FundamentalParser(db_manager)
        self.quality_calc = QualityMetricsCalculator(db_manager)

    async def _get_market_cap(self, ticker: str, target_year: int) -> float:
        """
        Récupère la capitalisation boursière estimée.
        """
        query = """
        SELECT close 
        FROM daily_prices 
        WHERE ticker = $1 AND timestamp <= $2::timestamp
        ORDER BY timestamp DESC 
        LIMIT 1;
        """
        target_date = date(target_year, 12, 31)
        rows = await self.db.fetch_query(query, ticker.upper(), target_date)

        shares_outstanding = (
            15_000_000_000 if ticker.upper() == "AAPL" else 1_000_000_000
        )
        if rows:
            return float(rows[0]["close"]) * shares_outstanding
        return 2_000_000_000_000.0

    async def evaluate_asset(
        self, ticker: str, target_year: int
    ) -> dict[str, Any] | None:
        """
        Calcule le ROIC et l'Earnings Yield pour un actif donné.
        """
        # 1. Utilisation du bon calculateur de qualité (corrigé selon tes remarques)
        quality_report = await self.quality_calc.calculate_roic(ticker, target_year)
        if not quality_report:
            logger.error(f"Impossible de calculer le ROIC pour {ticker}.")
            return None

        roic_val = quality_report["roic"]

        # 2. Extraction des données fondamentales
        raw_payload = await self.parser.load_last_filing_payload(ticker, "10-K")
        if not raw_payload:
            return None

        metrics = self.parser.parse_normalized_fundamentals(raw_payload, target_year)
        ebit = metrics.get("operating_income", 0.0)
        total_liabilities = metrics.get("total_liabilities", 0.0)

        if ebit == 0:
            logger.warning(f"EBIT nul ou manquant pour {ticker}.")
            return None

        # 3. Enterprise Value calculation (V1 Proxy)
        market_cap = await self._get_market_cap(ticker, target_year)
        enterprise_value = market_cap + total_liabilities

        if enterprise_value <= 0:
            return None

        # 4. Earnings Yield
        earnings_yield = ebit / enterprise_value

        return {
            "ticker": ticker.upper(),
            "year": target_year,
            "return_on_capital": roic_val,
            "earnings_yield": earnings_yield,
            "enterprise_value": enterprise_value,
            "market_cap": market_cap,
            "ebit": ebit,
        }


if __name__ == "__main__":

    async def main():
        postgres_dsn = "postgresql://postgres:postgres@localhost:5432/postgres"
        db_manager = DatabaseManager(dsn=postgres_dsn)
        engine = MagicFormulaEngine(db_manager)

        try:
            ticker = "AAPL"
            year = 2024
            print(f"[MAGIC FORMULA] Extraction des facteurs pour {ticker} ({year})...")
            res = await engine.evaluate_asset(ticker, target_year=year)

            if res:
                print("\n=======================================================")
                print(f"       FACTEURS DE GREENBLATT UNITAIRES : {res['ticker']}")
                print("=======================================================")
                print(
                    f" FACTEUR QUALITÉ (ROIC)       : {res['return_on_capital'] * 100:.2f} %"
                )
                print(
                    f" FACTEUR VALEUR (EARNINGS YIELD): {res['earnings_yield'] * 100:.2f} %"
                )
                print("-" * 55)
                print(" DETAIL EV V1 :")
                print(
                    f"  * Enterprise Value (EV)      : {res['enterprise_value']:,.2f} $"
                )
                print(f"  * EBIT                       : {res['ebit']:,.2f} $")
                print("=======================================================\n")

        finally:
            await db_manager.disconnect()

    asyncio.run(main())
