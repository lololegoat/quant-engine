"""
Module: Parseur et normalisateur des données fondamentales SEC XBRL.

Auteur: Quant-CTO-Architect

Description:
    Convertit les payloads SEC stockés dans PostgreSQL en objets
    FinancialMetrics fortement typés.

Architecture :
    PostgreSQL
        ↓
    raw_payload JSONB
        ↓
    FundamentalParser
        ↓
    FinancialMetrics
"""

from __future__ import annotations

import json
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from src.core.db_manager import DatabaseManager
from src.models.financial_metrics import FinancialMetrics
from src.utils.logger_config import setup_global_logging

logger = setup_global_logging()


class FundamentalParser:
    """
    Parseur central des données fondamentales.

    Cette classe est la seule autorisée à connaître
    la structure brute SEC/XBRL.

    Les calculateurs (ROIC, Altman, Piotroski, Beneish...)
    ne manipulent jamais les payloads JSON directement.
    """

    def __init__(self, db_manager: DatabaseManager):

        self.db = db_manager

        ####################################################################
        # Mapping SEC → Variables internes
        ####################################################################

        self.concept_mapping: Dict[str, List[str]] = {

            ################################################################
            # Income Statement
            ################################################################

            "revenues": [

                "Revenues",
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "SalesRevenueNet",
                "SalesRevenueGoodsNet"

            ],

            "cost_of_goods_sold": [

                "CostOfGoodsSold",
                "CostOfGoodsAndServicesSold",
                "CostOfRevenue"

            ],

            "gross_profit": [

                "GrossProfit"

            ],

            "operating_income": [

                "OperatingIncomeLoss"

            ],

            "net_income": [

                "NetIncomeLoss",
                "NetIncomeLossAvailableToCommonStockholdersBasic",
                "ProfitLoss"

            ],

            "depreciation_and_amortization": [

                "Depreciation",
                "DepreciationAndAmortization",
                "DepreciationDepletionAndAmortization"

            ],

            ################################################################
            # Balance Sheet
            ################################################################

            "cash_and_equivalents": [

                "CashAndCashEquivalentsAtCarryingValue"

            ],

            "receivables": [

                "AccountsReceivableNetCurrent",
                "ReceivablesNetCurrent"

            ],

            "inventory": [

                "InventoryNet",
                "Inventories"

            ],

            "current_assets": [

                "AssetsCurrent"

            ],

            "property_plant_equipment_net": [

                "PropertyPlantAndEquipmentNet"

            ],

            "total_assets": [

                "Assets"

            ],

            "current_liabilities": [

                "LiabilitiesCurrent"

            ],

            "short_term_debt": [

                "LongTermDebtCurrent",
                "ShortTermBorrowings"

            ],

            "long_term_debt": [

                "LongTermDebtNoncurrent"

            ],

            "total_liabilities": [

                "Liabilities"

            ],

            "retained_earnings": [

                "RetainedEarningsAccumulatedDeficit"

            ],

            "total_shareholders_equity": [

                "StockholdersEquity",
                "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"

            ],

            ################################################################
            # Cash Flow
            ################################################################

            "operating_cash_flow": [

                "NetCashProvidedByUsedInOperatingActivities"

            ],

            "capital_expenditures": [

                "PaymentsToAcquirePropertyPlantAndEquipment"

            ],

            ################################################################
            # Shares
            ################################################################

            "shares_outstanding": [

                "CommonStockSharesOutstanding",
                "EntityCommonStockSharesOutstanding"

            ]

        }

    ########################################################################
    # PRIVATE HELPERS
    ########################################################################

    @staticmethod
    def _safe_float(value: Any) -> float:
        """
        Convertit une valeur quelconque en float.
        """

        try:
            return float(value)
        except Exception:
            return 0.0

    @staticmethod
    def _is_valid_entry(entry: Dict[str, Any], fiscal_year: int) -> bool:
        """
        Vérifie qu'une entrée SEC correspond
        exactement à l'exercice fiscal demandé.
        """

        if entry.get("fy") != fiscal_year:
            return False

        if entry.get("form") != "10-K":
            return False

        return True
        ########################################################################
    # XBRL EXTRACTION
    ########################################################################

    def _extract_annual_fact(
        self,
        payload: Dict[str, Any],
        concept_names: List[str],
        fiscal_year: int
    ) -> float:
        """
        Recherche un concept XBRL dans le payload SEC et
        retourne sa valeur pour l'année fiscale demandée.
        """

        facts = payload.get("facts", {})

        namespaces = [
            facts.get("us-gaap", {}),
            facts.get("dei", {})
        ]

        for namespace in namespaces:

            for concept in concept_names:

                if concept not in namespace:
                    continue

                units = namespace[concept].get("units", {})

                for entries in units.values():

                    for entry in entries:

                        if not self._is_valid_entry(entry, fiscal_year):
                            continue

                        return self._safe_float(entry.get("val"))

        return 0.0


    ########################################################################

    def parse_normalized_fundamentals(
        self,
        raw_payload: Dict[str, Any],
        target_year: int
    ) -> Dict[str, float]:
        """
        Convertit un payload SEC brut en dictionnaire normalisé.
        """

        normalized: Dict[str, float] = {}

        for internal_name, xbrl_tags in self.concept_mapping.items():

            normalized[internal_name] = self._extract_annual_fact(
                raw_payload,
                xbrl_tags,
                target_year
            )

        return normalized

    async def load_last_filing_payload(
        self,
        ticker: str,
        form_type: str = "10-K"
    ) -> Optional[Dict[str, Any]]:
        """
        Récupère le dernier payload XBRL stocké pour un ticker et un type de formulaire.
        """
        query = """
            SELECT raw_payload 
            FROM fundamental_filings 
            WHERE ticker = $1 AND form_type = $2 
            ORDER BY filing_date DESC 
            LIMIT 1;
        """
        try:
            rows = await self.db.fetch_query(query, ticker.upper(), form_type)
            if rows:
                payload = rows[0]["raw_payload"]
                # asyncpg retourne le JSONB parsé en dict ou en string selon la config
                if isinstance(payload, str):
                    return json.loads(payload)
                return payload
            return None
        except Exception as e:
            logger.error(f"Erreur lors du chargement du payload pour {ticker} : {e}")
            return None

    async def get_normalized_fundamentals(
        self,
        ticker: str,
        target_year: int
    ) -> Optional[FinancialMetrics]:
        """
        Récupère, parse et normalise les données dans un DTO FinancialMetrics.
        """
        raw_payload = await self.load_last_filing_payload(ticker, "10-K")
        if not raw_payload:
            logger.warning(f"Aucun payload trouvé pour {ticker} lors de la normalisation.")
            return None

        # Extraction des données normalisées via le mapping XBRL
        normalized_data = self.parse_normalized_fundamentals(raw_payload, target_year)

        # Injection des métadonnées obligatoires pour le DTO
        normalized_data["ticker"] = ticker.upper()
        normalized_data["year"] = target_year

        return FinancialMetrics.from_dict(normalized_data)
