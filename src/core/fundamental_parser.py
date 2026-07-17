"""
Module: Parseur et normalisateur asynchrone des concepts comptables US-GAAP.
Auteur: Quant-CTO-Architect
Description: Extrait les données JSONB de la SEC et normalise les concepts financiers
             clés pour alimenter les modèles de valorisation et de notation de crédit.
"""

import asyncio
import json
import logging
from typing import Dict, Any, List, Optional
from src.core.db_manager import DatabaseManager
from src.utils.logger_config import setup_global_logging

# Initialisation du logger
logger = setup_global_logging()


class FundamentalParser:
    """
    Parseur chargé de traduire les concepts bruts de la taxonomie SEC US-GAAP
    en variables comptables normalisées pour le fonds.
    """

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

        # Dictionnaire de mapping pour pallier la diversité des tags de la SEC
        self.concept_mapping = {
            "net_income": [
                "NetIncomeLoss",
                "NetIncomeLossAvailableToCommonStockholdersBasic"
            ],
            "revenues": [
                "Revenues",
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "SalesRevenueNet"
            ],
            "total_assets": ["Assets"],
            "total_liabilities": [
                "Liabilities",
                "LiabilitiesCurrent"
            ],
            "operating_income": ["OperatingIncomeLoss"],
            "operating_cash_flow": [
                "NetCashProvidedByUsedInOperatingActivities"
            ],
            "capex": [
                "PaymentsToAcquirePropertyPlantAndEquipment"
            ]
        }

    async def load_last_filing_payload(
        self,
        ticker: str,
        form_type: str = "10-K"
    ) -> Optional[Dict[str, Any]]:
        """
        Récupère le dernier document comptable brut stocké en JSONB pour un actif.
        """

        query = """
        SELECT raw_payload
        FROM fundamental_filings
        WHERE ticker = $1 AND form_type = $2
        ORDER BY filing_date DESC
        LIMIT 1;
        """

        rows = await self.db.fetch_query(
            query,
            ticker.upper(),
            form_type
        )

        if rows:
            return json.loads(rows[0]["raw_payload"])

        return None

    def _extract_annual_fact(
        self,
        facts: Dict[str, Any],
        concept_keys: List[str],
        target_year: int
    ) -> float:
        """
        Scanne les synonymes d'un concept dans l'arbre SEC
        et extrait la valeur pour une année cible.
        """

        us_gaap_tree = facts.get(
            "facts",
            {}
        ).get(
            "us-gaap",
            {}
        )

        for key in concept_keys:

            if key in us_gaap_tree:

                units = us_gaap_tree[key].get("units", {})

                for unit_key in units.keys():

                    entries = units[unit_key]

                    for entry in entries:

                        if (
                            entry.get("form") == "10-K"
                            and entry.get("fy") == target_year
                        ):
                            return float(entry["val"])

        return 0.0

    def parse_normalized_fundamentals(
        self,
        raw_payload: Dict[str, Any],
        target_year: int
    ) -> Dict[str, float]:
        """
        Extrait et normalise les métriques financières.
        """

        normalized_data = {}

        for internal_key, sec_tags in self.concept_mapping.items():

            value = self._extract_annual_fact(
                raw_payload,
                sec_tags,
                target_year
            )

            normalized_data[internal_key] = value

        return normalized_data


if __name__ == "__main__":

    async def main():

        postgres_dsn = "postgresql://postgres:postgres@localhost:5432/postgres"

        db_manager = DatabaseManager(
            dsn=postgres_dsn
        )

        parser = FundamentalParser(db_manager)

        try:

            ticker_test = "AAPL"

            # Année fixe pour valider la récupération
            target_year_test = 2024

            # ======================================================
            # 1. Chargement du document JSONB depuis PostgreSQL
            # ======================================================

            raw_data = await parser.load_last_filing_payload(
                ticker_test,
                "10-K"
            )

            # ===== DEBUG =====
            print(raw_data.keys())
            print(raw_data["facts"].keys())
            print(list(raw_data["facts"]["us-gaap"].keys())[:30])
            # =================

            if not raw_data:
                print(
                    f"[ERREUR] Aucun rapport 10-K trouvé en base pour {ticker_test}. "
                    "Lance d'abord l'ETL 3.3."
                )
                return

            # ======================================================
            # 2. Parsing
            # ======================================================

            print(
                f"[PARSER] Extraction et normalisation des données financières "
                f"de {ticker_test} pour l'année {target_year_test}..."
            )

            metrics = parser.parse_normalized_fundamentals(
                raw_data,
                target_year=target_year_test
            )

            print("\n--- DIAGNOSTIC DE NORMALISATION ET MAPPING COMPTABLE ---")

            print(
                f"Actif analysé : {ticker_test} | "
                f"Exercice Fiscal : {target_year_test}"
            )

            print("-" * 55)

            print(
                f"  * Total Chiffre d'Affaires (Revenues)   : "
                f"{metrics['revenues']:,.2f} $"
            )

            print(
                f"  * Résultat Net (Net Income)             : "
                f"{metrics['net_income']:,.2f} $"
            )

            print(
                f"  * Résultat Opérationnel (EBIT)          : "
                f"{metrics['operating_income']:,.2f} $"
            )

            print(
                f"  * Total Actif au Bilan (Total Assets)   : "
                f"{metrics['total_assets']:,.2f} $"
            )

            print(
                f"  * Total Passif (Total Liabilities)      : "
                f"{metrics['total_liabilities']:,.2f} $"
            )

            print(
                f"  * Flux de Trésorerie Exploitation (OCF) : "
                f"{metrics['operating_cash_flow']:,.2f} $"
            )

            print(
                f"  * Dépenses d'Investissement (CapEx)     : "
                f"{metrics['capex']:,.2f} $"
            )

            print("-" * 55)

            if metrics["total_assets"] > 0:
                print(
                    "[SUCCÈS] Données extraites avec succès et structure relationnelle cohérente."
                )
            else:
                print(
                    "[ATTENTION] Certaines variables n'ont pas pu être associées au mapping standard."
                )

            print("--------------------------------------------------------\n")

        finally:
            await db_manager.disconnect()

    asyncio.run(main())