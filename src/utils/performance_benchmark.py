import logging
import time

import numpy as np
import pandas as pd
import polars as pl

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
)
logger = logging.getLogger(__name__)


class PortfolioPerformanceBenchmark:
    """
    Moteur de benchmark et d'optimisation de données pour comparer les performances
    de traitement algorithmique entre Pandas (itératif vs vectorisé) et Polars (Rust).
    """

    def __init__(self, num_rows: int = 1_000_000) -> None:
        """
        Initialise le jeu de données d'un million de lignes pour le benchmark.
        """
        self.num_rows: int = num_rows
        logger.info(
            f"Génération de {self.num_rows:,} lignes de données de marché fictives..."
        )

        # Génération déterministe
        rng = np.random.default_rng(42)
        dates = pd.date_range(start="2010-01-01", periods=self.num_rows, freq="s")
        prices = (
            np.cumsum(rng.normal(loc=0.0001, scale=0.02, size=self.num_rows)) + 100.0
        )
        volumes = rng.integers(low=100, high=10000, size=self.num_rows)

        self.pd_df: pd.DataFrame = pd.DataFrame(
            {"timestamp": dates, "close": prices, "volume": volumes}
        )

        # Conversion directe vers Polars (via PyArrow, sans copie mémoire)
        self.pl_df: pl.DataFrame = pl.from_pandas(self.pd_df)

    def optimize_pandas_memory(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Optimise l'utilisation de la mémoire RAM d'un DataFrame Pandas en modifiant
        les types numériques vers leurs équivalents plus légers (Downcasting).
        """
        start_mem = df.memory_usage(deep=True).sum() / (1024**2)
        optimized_df = df.copy()

        for col in optimized_df.columns:
            col_type = optimized_df[col].dtype

            if pd.api.types.is_numeric_dtype(col_type):
                c_min = optimized_df[col].min()
                c_max = optimized_df[col].max()

                if pd.api.types.is_integer_dtype(col_type):
                    if c_min > np.iinfo(np.int8).min and c_max < np.iinfo(np.int8).max:
                        optimized_df[col] = optimized_df[col].astype(np.int8)
                    elif (
                        c_min > np.iinfo(np.int16).min
                        and c_max < np.iinfo(np.int16).max
                    ):
                        optimized_df[col] = optimized_df[col].astype(np.int16)
                    elif (
                        c_min > np.iinfo(np.int32).min
                        and c_max < np.iinfo(np.int32).max
                    ):
                        optimized_df[col] = optimized_df[col].astype(np.int32)
                    else:
                        optimized_df[col] = optimized_df[col].astype(np.int64)
                else:
                    if (
                        c_min > np.finfo(np.float16).min
                        and c_max < np.finfo(np.float16).max
                    ):
                        optimized_df[col] = optimized_df[col].astype(
                            np.float32
                        )  # float16 est souvent lent en calcul CPU
                    elif (
                        c_min > np.finfo(np.float32).min
                        and c_max < np.finfo(np.float32).max
                    ):
                        optimized_df[col] = optimized_df[col].astype(np.float32)
                    else:
                        optimized_df[col] = optimized_df[col].astype(np.float64)

        end_mem = optimized_df.memory_usage(deep=True).sum() / (1024**2)
        reduction = ((start_mem - end_mem) / start_mem) * 100
        logger.info(
            f"Mémoire RAM initiale : {start_mem:.2f} MB | Optimisée : {end_mem:.2f} MB | Réduction : -{reduction:.2f}%"
        )
        return optimized_df

    def run_iterative_sma(self, window: int = 20) -> float:
        """
        Calcule une moyenne mobile simple (SMA) en itérant manuellement sur les lignes (Mauvaise pratique).
        """
        start_time = time.time()
        prices = self.pd_df["close"].values
        sma = np.empty_like(prices)

        # Itération manuelle lente
        for i in range(len(prices)):
            if i < window - 1:
                sma[i] = np.nan
            else:
                sma[i] = np.mean(prices[i - window + 1 : i + 1])

        execution_time = time.time() - start_time
        return execution_time

    def run_pandas_vectorized_sma(self, window: int = 20) -> float:
        """
        Calcule la SMA de manière vectorisée avec les fonctions intégrées de Pandas (Bonne pratique).
        """
        start_time = time.time()
        # Appel direct au moteur C optimisé de Pandas
        _ = self.pd_df["close"].rolling(window=window).mean()
        execution_time = time.time() - start_time
        return execution_time

    def run_polars_sma(self, window: int = 20) -> float:
        """
        Calcule la SMA en utilisant les expressions compilées de Polars (Pratique institutionnelle).
        """
        start_time = time.time()
        # Exploitation des calculs parallélisés en Rust
        _ = self.pl_df.select(pl.col("close").rolling_mean(window_size=window))
        execution_time = time.time() - start_time
        return execution_time


if __name__ == "__main__":
    # 1 million de lignes pour pousser les moteurs dans leurs retranchements
    benchmark = PortfolioPerformanceBenchmark(num_rows=1_000_000)

    logger.info("=== BENCHMARK OPTIMISATION MEMOIRE ===")
    _ = benchmark.optimize_pandas_memory(benchmark.pd_df)

    logger.info("=== BENCHMARK CALCUL TECHNIQUE (SMA-20) ===")

    # 1. Test Itératif (Attention, cela peut prendre de 1 à 3 secondes)
    logger.info("Calcul en cours : Itératif pur...")
    t_iter = benchmark.run_iterative_sma()
    logger.info(f"Temps d'exécution Itératif : {t_iter:.4f} secondes")

    # 2. Test Pandas Vectorisé
    logger.info("Calcul en cours : Pandas Vectorisé...")
    t_pandas = benchmark.run_pandas_vectorized_sma()
    logger.info(f"Temps d'exécution Pandas Vectorisé : {t_pandas:.4f} secondes")

    # 3. Test Polars
    logger.info("Calcul en cours : Polars Rust...")
    t_polars = benchmark.run_polars_sma()
    logger.info(f"Temps d'exécution Polars : {t_polars:.4f} secondes")

    # Résumé comparatif
    speedup_pandas = t_iter / t_pandas if t_pandas > 0 else 0
    speedup_polars = t_iter / t_polars if t_polars > 0 else 0
    speedup_polars_vs_pd = t_pandas / t_polars if t_polars > 0 else 0

    logger.info("=== RAPPORT DE PERFORMANCE ===")
    logger.info(
        f"Speedup Pandas Vectorisé vs Itératif : {speedup_pandas:.1f}x plus rapide"
    )
    logger.info(
        f"Speedup Polars vs Itératif           : {speedup_polars:.1f}x plus rapide"
    )
    logger.info(
        f"Polars vs Pandas Vectorisé           : {speedup_polars_vs_pd:.1f}x plus rapide"
    )
