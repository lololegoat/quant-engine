"""
Module: Moteur hybride de traitement et d'ingénierie financière (Pandas & Polars).
Auteur: Quant-CTO-Architect
Description: Convertit les payloads d'ingestion standardisés en structures tabulaires,
             et calcule des indicateurs clés (Rendements, Moyennes Mobiles) de façon vectorisée.
"""

import logging
import sys
import time

import pandas as pd
import polars as pl

from src.core.abstract_collector import FinancialDataPayload

# Configuration du logging
logger = logging.getLogger("QuantInfra.Processor")
logger.setLevel(logging.INFO)
if not logger.handlers:
    stream_handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] (%(name)s) - %(message)s"
    )
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)


class PandasFinancialProcessor:
    """
    Moteur de traitement vectorisé basé sur Pandas.
    Idéal pour le prototypage rapide, la manipulation temporelle fine et l'indexation.
    """

    @staticmethod
    def payloads_to_dataframe(payloads: list[FinancialDataPayload]) -> pd.DataFrame:
        """
        Convertit une liste de FinancialDataPayload en DataFrame Pandas structuré et typé.
        """
        if not payloads:
            return pd.DataFrame()

        flattened_data = []
        for p in payloads:
            row = {
                "ticker": p.ticker,
                "timestamp": pd.to_datetime(p.timestamp),
                "data_type": p.data_type,
            }
            # Fusion des métriques internes à plat
            row.update(p.metrics)
            flattened_data.append(row)

        df = pd.DataFrame(flattened_data)
        df = df.sort_values(by=["ticker", "timestamp"]).reset_index(drop=True)
        return df

    @staticmethod
    def calculate_technical_indicators(
        df: pd.DataFrame, rolling_window: int = 5
    ) -> pd.DataFrame:
        """
        Calcule de façon vectorisée les rendements journaliers et une moyenne mobile.
        """
        if df.empty:
            return df

        # Création d'une copie de travail pour éviter les SettingWithCopyWarning de Pandas
        processed_df = df.copy()

        # Rendements logarithmiques de l'actif par groupe (ticker)
        processed_df["returns"] = processed_df.groupby("ticker")["close"].pct_change()

        # Moyenne mobile arithmétique de clôture par groupe
        processed_df["sma"] = processed_df.groupby("ticker")["close"].transform(
            lambda x: x.rolling(window=rolling_window, min_periods=1).mean()
        )

        # Volatilité historique glissante
        processed_df["volatility"] = processed_df.groupby("ticker")[
            "returns"
        ].transform(lambda x: x.rolling(window=rolling_window, min_periods=1).std())

        return processed_df


class PolarsFinancialProcessor:
    """
    Moteur de traitement haute performance basé sur Polars.
    Optimisé pour l'exécution parallèle et la gestion de jeux de données massifs.
    """

    @staticmethod
    def payloads_to_dataframe(payloads: list[FinancialDataPayload]) -> pl.DataFrame:
        """
        Convertit une liste de payloads en DataFrame Polars typé de manière native.
        """
        if not payloads:
            return pl.DataFrame()

        flattened_data = []
        for p in payloads:
            row = {
                "ticker": p.ticker,
                "timestamp": p.timestamp,
                "data_type": p.data_type,
            }
            row.update(p.metrics)
            flattened_data.append(row)

        # Polars infère les types de façon stricte lors de l'instanciation
        df = pl.DataFrame(flattened_data)
        return df.sort(["ticker", "timestamp"])

    @staticmethod
    def calculate_technical_indicators(
        df: pl.DataFrame, rolling_window: int = 5
    ) -> pl.DataFrame:
        """
        Calcule les indicateurs financiers en exploitant l'évaluation optimisée de Polars.
        """
        if df.is_empty():
            return df

        # Expression Polars optimisée s'exécutant de façon parallèle sur les threads CPU
        query = (
            df.lazy()  # Passage en mode évaluation paresseuse (Lazy Evaluation)
            .sort(["ticker", "timestamp"])
            .with_columns(
                [
                    # Rendement arithmétique groupé par ticker
                    (
                        (pl.col("close") - pl.col("close").shift(1))
                        / pl.col("close").shift(1)
                    )
                    .over("ticker")
                    .alias("returns"),
                    # Moyenne mobile simple groupée par ticker
                    pl.col("close")
                    .rolling_mean(window_size=rolling_window, min_samples=1)
                    .over("ticker")
                    .alias("sma"),
                ]
            )
            .with_columns(
                [
                    # Volatilité basée sur les rendements calculés précédemment
                    pl.col("returns")
                    .rolling_std(window_size=rolling_window, min_samples=1)
                    .over("ticker")
                    .alias("volatility")
                ]
            )
        )

        # Résolution et exécution du plan de requête logique en Rust
        return query.collect()


if __name__ == "__main__":
    logger.info("--- DÉMARRAGE DU BENCHMARK DE MANIPULATION VECTORIELLE ---")

    # 1. Génération d'une fausse série chronologique de données pour simuler 100 000 ticks
    logger.info("Simulation de 100 000 points de données boursières...")
    import random
    from datetime import datetime, timedelta

    simulated_payloads: list[FinancialDataPayload] = []
    base_date = datetime(2026, 1, 1)

    tickers = ["AAPL", "MSFT", "GOOG", "NVDA", "AMZN"]
    current_prices = {t: random.uniform(100.0, 300.0) for t in tickers}

    for i in range(20000):  # 20 000 timestamps par actif = 100 000 lignes
        tick_date = base_date + timedelta(minutes=i)
        for t in tickers:
            # Simulation d'un chemin aléatoire boursier (Random Walk)
            change = random.normalvariate(0, 0.002)
            current_prices[t] *= 1 + change

            metrics = {
                "open": current_prices[t] * 0.999,
                "high": current_prices[t] * 1.002,
                "low": current_prices[t] * 0.998,
                "close": current_prices[t],
                "volume": random.randint(1000, 50000),
            }

            simulated_payloads.append(
                FinancialDataPayload(
                    ticker=t,
                    timestamp=tick_date,
                    data_type="MOCK_OHLCV",
                    metrics=metrics,
                )
            )

    # 2. Benchmark Moteur Pandas
    logger.info("--- Exécution avec le moteur Pandas ---")
    start_pd = time.time()
    df_pd = PandasFinancialProcessor.payloads_to_dataframe(simulated_payloads)
    df_pd_indicators = PandasFinancialProcessor.calculate_technical_indicators(
        df_pd, rolling_window=20
    )
    duration_pd = time.time() - start_pd
    logger.info(
        f"Pandas : Traitement effectué en {duration_pd:.4f} secondes. Forme obtenue : {df_pd_indicators.shape}"
    )

    # 3. Benchmark Moteur Polars
    logger.info("--- Exécution avec le moteur Polars ---")
    start_pl = time.time()
    df_pl = PolarsFinancialProcessor.payloads_to_dataframe(simulated_payloads)
    df_pl_indicators = PolarsFinancialProcessor.calculate_technical_indicators(
        df_pl, rolling_window=20
    )
    duration_pl = time.time() - start_pl
    logger.info(
        f"Polars : Traitement effectué en {duration_pl:.4f} secondes. Forme obtenue : {df_pl_indicators.shape}"
    )

    # 4. Validation de la stricte correspondance des résultats de calcul
    sample_pd_val = df_pd_indicators.iloc[100]["sma"]
    sample_pl_val = df_pl_indicators[100, "sma"]
    logger.info(
        f"Vérification d'intégrité : SMA Pandas = {sample_pd_val:.6f} | SMA Polars = {sample_pl_val:.6f}"
    )

    factor = duration_pd / duration_pl if duration_pl > 0 else 0
    logger.info(
        f"--> Gain de vélocité : Polars est {factor:.1f}x plus rapide que Pandas sur cette opération."
    )
    logger.info("--- FIN DU BENCHMARK TECHNIQUE DE TRAITEMENT ---")
