"""
Module: Calculateur et évaluateur quantitatif du Beneish M-Score (8-variable model).
Auteur: Quant-CTO-Architect
Description: Permet de détecter statistiquement la probabilité de manipulation
             comptable et de fraude sur les bénéfices rapportés par l'émetteur.
"""

import asyncio
from typing import Any

from src.core.db_manager import DatabaseManager
from src.core.fundamental_parser import FundamentalParser
from src.utils.logger_config import setup_global_logging

logger = setup_global_logging()


class BeneishMScorer:
    """
    Moteur de détection des fraudes et anomalies comptables via le modèle de Beneish.
    """

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
        self.parser = FundamentalParser(db_manager)

    async def calculate_m_score(
        self, ticker: str, target_year: int
    ) -> dict[str, Any] | None:
        """
        Calcule les 8 indices du modèle de Beneish et retourne le M-Score composite final.
        """
        raw_payload = await self.parser.load_last_filing_payload(ticker, "10-K")
        if not raw_payload:
            logger.error(
                f"Impossible de calculer le Beneish M-Score pour {ticker}. Aucun 10-K trouvé."
            )
            return None

        m_t = self.parser.parse_normalized_fundamentals(raw_payload, target_year)
        m_t1 = self.parser.parse_normalized_fundamentals(raw_payload, target_year - 1)

        rev_t, rev_t1 = m_t.get("revenues", 0.0), m_t1.get("revenues", 0.0)
        ebit_t, ebit_t1 = m_t.get("operating_income", 0.0), m_t1.get(
            "operating_income", 0.0
        )
        assets_t, assets_t1 = m_t.get("total_assets", 0.0), m_t1.get(
            "total_assets", 0.0
        )
        liab_t, liab_t1 = m_t.get("total_liabilities", 0.0), m_t1.get(
            "total_liabilities", 0.0
        )
        ni_t = m_t.get("net_income", 0.0)
        ocf_t = m_t.get("operating_cash_flow", 0.0)

        if assets_t == 0 or assets_t1 == 0 or rev_t == 0 or rev_t1 == 0:
            logger.warning(
                f"Données historiques manquantes ou à zéro pour le M-Score de {ticker}."
            )
            return None

        # --- INDICES V1 (PROXIES ET CONSTANTES D'INFRASTRUCTURE AVANT V2 XBRL) ---
        dsri = 1.0  # Days Sales in Receivables Index (Sera calculé via Accounts Receivable en V2)

        margin_t = ebit_t / rev_t if rev_t > 0 else 0
        margin_t1 = ebit_t1 / rev_t1 if rev_t1 > 0 else 0
        gmi = (
            margin_t1 / margin_t if margin_t > 0 else 1.0
        )  # Gross Margin Index (Proxy via Marge EBIT)

        aqi_t = 1.0 - ((m_t.get("capex", 0.0) * 2) / assets_t)
        aqi_t1 = 1.0 - ((m_t1.get("capex", 0.0) * 2) / assets_t1)
        aqi = aqi_t / aqi_t1 if aqi_t1 > 0 else 1.0  # Asset Quality Index

        sgi = rev_t / rev_t1  # Sales Growth Index
        depi = 1.0  # Depreciation Index (Sera calculé via Depreciation & Amortization en V2)
        sgai = 1.0  # SG&A Expenses Index (Sera calculé via SG&A Tangible en V2)

        lev_t = liab_t / assets_t
        lev_t1 = liab_t1 / assets_t1
        lvgi = lev_t / lev_t1 if lev_t1 > 0 else 1.0  # Leverage Index

        tata = (
            ni_t - ocf_t
        ) / assets_t  # Total Accruals to Total Assets (Crucial pour la manipulation)

        # Équation officielle à 8 variables de Messod Beneish
        m_score = (
            -4.84
            + (0.920 * dsri)
            + (0.528 * gmi)
            + (0.404 * aqi)
            + (0.892 * sgi)
            + (0.115 * depi)
            - (0.172 * sgai)
            + (4.037 * tata)
            + (0.0327 * lvgi)
        )

        manipulator_probable = m_score > -1.78

        return {
            "ticker": ticker.upper(),
            "year": target_year,
            "m_score": m_score,
            "manipulator_probable": manipulator_probable,
            "indices": {
                "dsri": dsri,
                "gmi": gmi,
                "aqi": aqi,
                "sgi": sgi,
                "depi": depi,
                "sgai": sgai,
                "lvgi": lvgi,
                "tata": tata,
            },
        }


if __name__ == "__main__":

    async def main():
        postgres_dsn = "postgresql://postgres:postgres@localhost:5432/postgres"
        db_manager = DatabaseManager(dsn=postgres_dsn)
        scorer = BeneishMScorer(db_manager)

        try:
            ticker = "AAPL"
            year = 2024
            print(
                f"[BENEISH] Analyse de conformité comptable pour {ticker} en {year}..."
            )
            res = await scorer.calculate_m_score(ticker, target_year=year)

            if res:
                print("\n=======================================================")
                print(
                    f"     AUDIT QUANTITATIF BENEISH M-SCORE : {res['ticker']} ({res['year']})"
                )
                print("=======================================================")
                print(f" BENEISH M-SCORE FINAL : {res['m_score']:.4f}")
                print("-" * 55)
                print(" DIAGNOSTIC STATISTIQUE :")
                if res["manipulator_probable"]:
                    print(
                        "🔴 ATTENTION : Profil de manipulateur comptable probable (Score > -1.78)."
                    )
                else:
                    print(
                        "🟢 CONFORME : Faible probabilité de manipulation des bénéfices (Score <= -1.78)."
                    )
                print("-" * 55)
                print(" VALEURS DES SOUS-INDICES DISPONIBLES :")
                print(
                    f"  * GMI  (Proxy Marge Opérationnelle) : {res['indices']['gmi']:.4f}"
                )
                print(
                    f"  * AQI  (Qualité des Actifs)         : {res['indices']['aqi']:.4f}"
                )
                print(
                    f"  * SGI  (Indice Croissance CA)       : {res['indices']['sgi']:.4f}"
                )
                print(
                    f"  * LVGI (Indice de Levier Global)    : {res['indices']['lvgi']:.4f}"
                )
                print(
                    f"  * TATA (Poids Réel des Accruals)    : {res['indices']['tata']:.4f}"
                )
                print("=======================================================\n")

        finally:
            await db_manager.disconnect()

    asyncio.run(main())
