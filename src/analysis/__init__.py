"""Module d'analyse quantitative et de validation de modeles."""

from .purged_cv import PurgeEmbargoConfig, PurgedGroupTimeSeriesSplit

__all__ = ["PurgedGroupTimeSeriesSplit", "PurgeEmbargoConfig"]