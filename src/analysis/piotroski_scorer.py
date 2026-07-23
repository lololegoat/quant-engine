"""
Module: Calculateur du score de santé financière - Piotroski F-Score (V2).
Auteur: Quant-CTO-Architect
Description: Calcule le score de Piotroski (0 à 9) de manière strictement modulaire
             en consommant le DTO FinancialMetrics pour l'année N et N-1.
"""

import asyncio
from typing import Any

from src.core.db_manager import DatabaseManager
from src.core.fundamental_parser import FundamentalParser
from src.models.financial_metrics import FinancialMetrics
from src.utils.logger_config import setup_global_logging

logger = setup_global_logging()


class PiotroskiFScoreCalculator:
    """
    Moteur d'évaluation binaire de la santé financière d'une entreprise (Facteur Qualité).
    """

    def __init__(self):
        pass

    def _evaluate_profitability(
        self, cur: FinancialMetrics, pri: FinancialMetrics
    ) -> dict[str, int]:
        """Calcule les 4 critères de rentabilité (Max 4 points)"""
        roa_cur = cur.net_income / max(cur.total_assets, 1.0)
        roa_pri = pri.net_income / max(pri.total_assets, 1.0)
        cfo_cur = cur.operating_cash_flow / max(cur.total_assets, 1.0)

        return {
            "positive_roa": 1 if cur.net_income > 0 else 0,
            "positive_cfo": 1 if cur.operating_cash_flow > 0 else 0,
            "increasing_roa": 1 if roa_cur > roa_pri else 0,
            "cfo_over_roa": 1 if cfo_cur > roa_cur else 0,
        }

    def _evaluate_leverage_liquidity(
        self, cur: FinancialMetrics, pri: FinancialMetrics
    ) -> dict[str, int]:
        """Calcule les 3 critères d'effet de levier et de liquidité (Max 3 points)"""
        lev_cur = cur.long_term_debt / max(cur.total_assets, 1.0)
        lev_pri = pri.long_term_debt / max(pri.total_assets, 1.0)

        curr_ratio_cur = cur.current_assets / max(cur.current_liabilities, 1.0)
        curr_ratio_pri = pri.current_assets / max(pri.current_liabilities, 1.0)

        # Critère 7 : Pas d'émission d'actions (pas de dilution)
        no_dilution = (
            1
            if cur.common_stock_shares_outstanding
            <= pri.common_stock_shares_outstanding
            else 0
        )

        return {
            "decreasing_leverage": 1 if lev_cur < lev_pri else 0,
            "increasing_liquidity": 1 if curr_ratio_cur > curr_ratio_pri else 0,
            "no_dilution": no_dilution,
        }

    def _evaluate_efficiency(
        self, cur: FinancialMetrics, pri: FinancialMetrics
    ) -> dict[str, int]:
        """Calcule les 2 critères d'efficacité opérationnelle (Max 2 points)"""
        gross_margin_cur = cur.gross_profit / max(cur.revenues, 1.0)
        gross_margin_pri = pri.gross_profit / max(pri.revenues, 1.0)

        asset_turn_cur = cur.revenues / max(cur.total_assets, 1.0)
        asset_turn_pri = pri.revenues / max(pri.total_assets, 1.0)

        return {
            "increasing_margin": 1 if gross_margin_cur > gross_margin_pri else 0,
            "increasing_turnover": 1 if asset_turn_cur > asset_turn_pri else 0,
        }

    def compute_f_score(
        self, metrics_current: FinancialMetrics, metrics_prior: FinancialMetrics
    ) -> dict[str, Any]:
        """
        Calcule le F-Score global en agrégeant les sous-composants.
        """
        ticker = metrics_current.ticker
        if ticker != metrics_prior.ticker:
            raise ValueError(
                f"Incohérence des tickers pour le calcul comparatif N/N-1 : {ticker} vs {metrics_prior.ticker}"
            )

        # Exécution des calculs factoriels
        prof_dict = self._evaluate_profitability(metrics_current, metrics_prior)
        lev_dict = self._evaluate_leverage_liquidity(metrics_current, metrics_prior)
        eff_dict = self._evaluate_efficiency(metrics_current, metrics_prior)

        # Fusion des résultats détaillés
        detailed_scores = {**prof_dict, **lev_dict, **eff_dict}
        total_f_score = sum(detailed_scores.values())

        return {
            "ticker": ticker,
            "year": metrics_current.year,
            "f_score": total_f_score,
            "details": detailed_scores,
        }


if __name__ == "__main__":

    async def main():
        postgres_dsn = "postgresql://postgres:postgres@localhost:5432/postgres"
        db_manager = DatabaseManager(dsn=postgres_dsn)
        parser = FundamentalParser(db_manager)
        f_score_calc = PiotroskiFScoreCalculator()

        try:
            ticker = "AAPL"
            year_n = 2024
            year_n_minus_1 = 2023

            print(
                f"[PIOTROSKI V2] Test de calcul pour {ticker} (Année {year_n} vs {year_n_minus_1})..."
            )
            await db_manager.connect()

            # Extraction des deux DTO requis
            metrics_n = await parser.get_normalized_fundamentals(ticker, year_n)
            metrics_n_1 = await parser.get_normalized_fundamentals(
                ticker, year_n_minus_1
            )

            if not metrics_n or not metrics_n_1:
                print(
                    "[✖] Erreur : Données fondamentales insuffisantes en base (N ou N-1 manquant)."
                )
                return

            # Calcul du score
            results = f_score_calc.compute_f_score(metrics_n, metrics_n_1)

            print("\n=======================================================")
            print("        VÉRIFICATION CALCULATEUR PIOTROSKI V2")
            print("=======================================================")
            print(f" Ticker / Année        : {results['ticker']} | {results['year']}")
            print(f" F-Score Final (0-9)   : {results['f_score']} / 9")
            print("--- Détail des Critères ---")
            for critere, valeur in results["details"].items():
                print(f" {critere:<22} : {valeur}")
            print("=======================================================\n")

        except Exception as e:
            print(f"Erreur d'exécution : {e}")
        finally:
            await db_manager.disconnect()

    asyncio.run(main())
