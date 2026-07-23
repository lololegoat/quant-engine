"""Module de validation croisee chronologique avancee pour series temporelles financieres.

Ce module implemente la Purged & Embargoed Cross-Validation selon les
travaux de Marcos Lopez de Prado (Advances in Financial Machine Learning).
Il elimine le look-ahead bias et l'overlap bias induits par des labels
s'etendant sur plusieurs pas de temps (ex: Triple Barrier Method).
"""

from collections.abc import Generator, Sequence
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from sklearn.model_selection import BaseCrossValidator


class PurgeEmbargoConfig(BaseModel):
    """Validation stricte Pydantic pour la configuration de la purge et de l'embargo.

    Attributes:
        n_splits: Nombre de folds de validation croisee.
        pct_embargo: Fraction de l'ensemble de donnees appliquee comme embargo post-test.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    n_splits: int = Field(gt=1, description="Le nombre de folds doit etre >= 2.")
    pct_embargo: float = Field(
        ge=0.0,
        lt=0.5,
        description="Le pourcentage d'embargo doit etre dans [0.0, 0.5).",
    )


class PurgedGroupTimeSeriesSplit(BaseCrossValidator):
    """Purged and Embargoed Time Series Cross-Validator.

    Garantit l'absence de fuite temporelle via :
    1. Purge : Suppression des echantillons d'entrainement dont l'intervalle de
       label chevauche la fenetre de test.
    2. Embargo : Exclusion d'un intervalle temporel apres la fenetre de test
       pour eliminer l'autocorrelation residuelle.
    """

    def __init__(
        self,
        n_splits: int = 5,
        pct_embargo: float = 0.01,
        samples_info_sets: pd.Series | None = None,
    ) -> None:
        """Initialise le validateur croise.

        Args:
            n_splits: Nombre de divisions.
            pct_embargo: Fraction du dataset appliquee en embargo.
            samples_info_sets: Series Pandas dont l'index represente les t1_start
                et les valeurs representent les t1_end (dates de cloture du label).
        """
        self.config = PurgeEmbargoConfig(n_splits=n_splits, pct_embargo=pct_embargo)
        if samples_info_sets is not None:
            if not isinstance(samples_info_sets, pd.Series):
                raise TypeError("samples_info_sets doit etre une pd.Series Pandas.")
            if not isinstance(samples_info_sets.index, pd.DatetimeIndex):
                raise TypeError(
                    "L'index de samples_info_sets doit etre un DatetimeIndex."
                )
        self.samples_info_sets = samples_info_sets

    def get_n_splits(
        self,
        X: Sequence[Any] | None = None,
        y: Sequence[Any] | None = None,
        groups: Sequence[Any] | None = None,
    ) -> int:
        """Retourne le nombre d'intervalles de separation."""
        return self.config.n_splits

    def split(
        self,
        X: pd.DataFrame | np.ndarray,
        y: pd.Series | np.ndarray | None = None,
        groups: Sequence[Any] | None = None,
    ) -> Generator[tuple[np.ndarray, np.ndarray], None, None]:
        """Genere les indices d'entrainement et de test sans fuite d'information.

        Args:
            X: Matrice de donnees d'entree.
            y: Vecteur cible optionnel.
            groups: Inutilise, conserve pour compatibilite scikit-learn.

        Yields:
            Tuple (train_indices, test_indices) de tableaux Numpy 1D d'entiers.
        """
        if isinstance(X, pd.DataFrame):
            indices = np.arange(len(X))
            time_index = X.index
        else:
            indices = np.arange(X.shape[0])
            if self.samples_info_sets is not None:
                time_index = self.samples_info_sets.index
            else:
                time_index = pd.date_range(
                    start="2000-01-01", periods=len(indices), freq="D"
                )

        if not isinstance(time_index, pd.DatetimeIndex):
            raise ValueError(
                "Les donnees doivent posseder un DatetimeIndex pour effectuer la purge."
            )

        if self.samples_info_sets is None:
            info_sets = pd.Series(time_index, index=time_index)
        else:
            info_sets = self.samples_info_sets

        n_samples = len(indices)
        embargo_offset = int(n_samples * self.config.pct_embargo)
        fold_bounds = [
            (
                int(i * n_samples / self.config.n_splits),
                int((i + 1) * n_samples / self.config.n_splits),
            )
            for i in range(self.config.n_splits)
        ]

        for test_start, test_end in fold_bounds:
            test_indices = indices[test_start:test_end]
            test_times = time_index[test_start:test_end]

            test_min_time = test_times.min()
            test_max_time = test_times.max()

            train_mask = pd.Series(True, index=time_index)

            # Execution de la Purge
            for idx in range(n_samples):
                t_start = time_index[idx]
                t_end = info_sets.iloc[idx]

                if (t_start <= test_max_time) and (t_end >= test_min_time):
                    train_mask.iloc[idx] = False

            # Execution de l'Embargo
            if embargo_offset > 0 and test_end < n_samples:
                embargo_limit = min(n_samples, test_end + embargo_offset)
                train_mask.iloc[test_end:embargo_limit] = False

            train_indices = indices[train_mask.values]
            yield train_indices, test_indices
