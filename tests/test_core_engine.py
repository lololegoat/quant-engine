"""
Module: Suite de tests unitaires pour l'infrastructure logicielle du fonds.
Auteur: Quant-CTO-Architect
Description: Valide le comportement fonctionnel du Rate Limiter asynchrone et
             l'exactitude mathématique des processeurs de calcul (Pandas/Polars).
"""

import asyncio
import time
from datetime import datetime

import pandas as pd
import polars as pl
import pytest

from src.core.abstract_collector import FinancialDataPayload
from src.core.async_limiter import AsyncRateLimiter
from src.core.data_processor import PandasFinancialProcessor, PolarsFinancialProcessor


@pytest.fixture
def sample_payloads() -> list[FinancialDataPayload]:
    """
    Génère un jeu de payloads financiers de test d'une taille maîtrisée.
    """
    return [
        FinancialDataPayload(
            "AAPL",
            datetime(2026, 1, 1),
            "OHLCV",
            {"open": 100.0, "high": 105.0, "low": 95.0, "close": 102.0, "volume": 1000},
        ),
        FinancialDataPayload(
            "AAPL",
            datetime(2026, 1, 2),
            "OHLCV",
            {
                "open": 102.0,
                "high": 108.0,
                "low": 101.0,
                "close": 106.0,
                "volume": 1200,
            },
        ),
        FinancialDataPayload(
            "AAPL",
            datetime(2026, 1, 3),
            "OHLCV",
            {
                "open": 106.0,
                "high": 107.0,
                "low": 103.0,
                "close": 104.0,
                "volume": 1100,
            },
        ),
        FinancialDataPayload(
            "AAPL",
            datetime(2026, 1, 4),
            "OHLCV",
            {
                "open": 104.0,
                "high": 110.0,
                "low": 104.0,
                "close": 109.0,
                "volume": 1500,
            },
        ),
        FinancialDataPayload(
            "AAPL",
            datetime(2026, 1, 5),
            "OHLCV",
            {
                "open": 109.0,
                "high": 112.0,
                "low": 108.0,
                "close": 111.0,
                "volume": 1800,
            },
        ),
    ]


def test_pandas_processor_calculation(sample_payloads):
    """
    Vérifie la transformation et le calcul des indicateurs via le moteur Pandas.
    """
    df = PandasFinancialProcessor.payloads_to_dataframe(sample_payloads)
    assert not df.empty, "Le DataFrame Pandas ne devrait pas être vide."
    assert len(df) == 5, f"Attendu : 5 lignes, Obtenu : {len(df)}"

    df_indicators = PandasFinancialProcessor.calculate_technical_indicators(
        df, rolling_window=3
    )

    # Les rendements de la première ligne doivent être NaN (pas de valeur passée)
    assert pd.isna(df_indicators.iloc[0]["returns"])

    # Vérification d'un calcul de SMA
    expected_sma_3 = (102.0 + 106.0 + 104.0) / 3.0
    assert (
        abs(df_indicators.iloc[2]["sma"] - expected_sma_3) < 1e-6
    ), "Calcul SMA Pandas incorrect."


def test_polars_processor_calculation(sample_payloads):
    """
    Vérifie la transformation et le calcul des indicateurs via le moteur Polars.
    """
    df = PolarsFinancialProcessor.payloads_to_dataframe(sample_payloads)
    assert isinstance(
        df, pl.DataFrame
    ), "Le type de retour doit être un DataFrame Polars."

    df_indicators = PolarsFinancialProcessor.calculate_technical_indicators(
        df, rolling_window=3
    )

    # Premier élément null pour les rendements
    assert df_indicators[0, "returns"] is None

    # Vérification d'un calcul de SMA
    expected_sma_3 = (102.0 + 106.0 + 104.0) / 3.0
    assert (
        abs(df_indicators[2, "sma"] - expected_sma_3) < 1e-6
    ), "Calcul SMA Polars incorrect."


@pytest.mark.asyncio
async def test_rate_limiter_strictness():
    """
    Valide que le RateLimiter asynchrone ralentit correctement les exécutions hors quota.
    """
    # Max 3 requêtes par 0.5 seconde
    limiter = AsyncRateLimiter(max_requests=3, time_window=0.5)

    start_time = time.time()

    async def worker():
        async with limiter:
            await asyncio.sleep(0.01)  # Tâche rapide

    # Nous lançons 4 tâches. Les 3 premières passent immédiatement,
    # la 4ème doit attendre la fin de la fenêtre de 0.5s.
    await asyncio.gather(worker(), worker(), worker(), worker())

    duration = time.time() - start_time
    # La durée totale doit impérativement être supérieure à 0.45 seconde suite à la pause induite
    assert (
        duration >= 0.45
    ), f"Le RateLimiter n'a pas retenu la 4ème requête. Durée : {duration:.2f}s"
