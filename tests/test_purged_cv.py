"""Suite de tests unitaires, d'integration et de propriete pour le validateur Purged CV."""

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.analysis.purged_cv import PurgedGroupTimeSeriesSplit, PurgeEmbargoConfig


def generate_synthetic_data(n_samples: int = 100) -> tuple[pd.DataFrame, pd.Series]:
    """Genere des donnees synthetiques avec des horodatages et des fins de labels chevauchantes."""
    dates = pd.date_range(start="2025-01-01", periods=n_samples, freq="1h")
    X = pd.DataFrame({"feature_alpha": np.random.randn(n_samples)}, index=dates)
    # Les labels se terminent 4 heures apres l'evenement
    t1 = pd.Series(dates + pd.Timedelta(hours=4), index=dates)
    return X, t1


def test_config_pydantic_bounds() -> None:
    """Valide les contraintes aux limites des parametres de configuration."""
    cfg = PurgeEmbargoConfig(n_splits=4, pct_embargo=0.02)
    assert cfg.n_splits == 4
    assert cfg.pct_embargo == 0.02

    with pytest.raises(ValueError):
        PurgeEmbargoConfig(n_splits=1, pct_embargo=0.01)

    with pytest.raises(ValueError):
        PurgeEmbargoConfig(n_splits=5, pct_embargo=0.55)


def test_purged_split_disjoint() -> None:
    """Verifie que les ensembles train et test ne contiennent aucun indice commun."""
    X, t1 = generate_synthetic_data(120)
    cv = PurgedGroupTimeSeriesSplit(n_splits=6, pct_embargo=0.02, samples_info_sets=t1)

    for train_idx, test_idx in cv.split(X):
        intersection = np.intersect1d(train_idx, test_idx)
        assert len(intersection) == 0


def test_embargo_isolation() -> None:
    """Valide l'exclusion stricte des observations situées immédiatement après le test."""
    X, t1 = generate_synthetic_data(100)
    pct_embargo = 0.05
    cv = PurgedGroupTimeSeriesSplit(
        n_splits=5, pct_embargo=pct_embargo, samples_info_sets=t1
    )

    splits = list(cv.split(X))
    train_idx_f0, test_idx_f0 = splits[0]

    max_test_idx = test_idx_f0.max()
    embargo_length = int(len(X) * pct_embargo)

    for idx in range(max_test_idx + 1, max_test_idx + 1 + embargo_length):
        assert idx not in train_idx_f0


@given(
    n_samples=st.integers(min_value=40, max_value=150),
    n_splits=st.integers(min_value=2, max_value=6),
)
def test_property_no_overlap(n_samples: int, n_splits: int) -> None:
    """Test de propriete s'assurant de l'etancheite absolue entre train et test."""
    X, t1 = generate_synthetic_data(n_samples)
    cv = PurgedGroupTimeSeriesSplit(
        n_splits=n_splits, pct_embargo=0.01, samples_info_sets=t1
    )

    for train_idx, test_idx in cv.split(X):
        assert set(train_idx).isdisjoint(set(test_idx))
