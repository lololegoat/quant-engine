"""
Configuration centrale du module d'ingestion et d'allocation mémoire.
Définit les paramètres système immuables, l'alignement mémoire et les constantes de microstructure.
"""

from functools import lru_cache
from typing import Final, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, PositiveInt, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Constantes système et invariants matériels
DEFAULT_ALIGNMENT_BYTES: Final[int] = 64
DEFAULT_CHUNK_SIZE: Final[int] = 65536
DEFAULT_IO_BUFFER_BYTES: Final[int] = 8 * 1024 * 1024  # 8 MiB
DEFAULT_MAX_WORKERS: Final[int] = 16
DEFAULT_VOLUME_THRESHOLD: Final[float] = 10000.0
DEFAULT_DOLLAR_THRESHOLD: Final[float] = 1000000.0
DEFAULT_ALPHA_DECAY: Final[float] = 0.05
DEFAULT_PARQUET_COMPRESSION_LEVEL: Final[int] = 3


class IngestionConfig(BaseSettings):
    """
    Paramètres d'exécution pour le pipeline d'ingestion, d'allocation Arrow et de construction de barres.
    """

    model_config = SettingsConfigDict(
        env_prefix="QUANT_INGESTION_",
        case_sensitive=False,
        frozen=True,
        extra="ignore",
    )

    # -------------------------------------------------------------------------
    # PARAMÈTRES D'ALLOCATION MÉMOIRE ET I/O
    # -------------------------------------------------------------------------
    memory_alignment_bytes: PositiveInt = Field(
        default=DEFAULT_ALIGNMENT_BYTES,
        description=(
            "Alignement mémoire en octets pour les structures PyArrow et buffers L1/L2. "
            "Doit être un multiple de 32 octets supérieur ou égal à 32 (AVX2 / AVX-512)."
        ),
    )
    default_arrow_chunk_size: PositiveInt = Field(
        default=DEFAULT_CHUNK_SIZE,
        description=(
            "Nombre de lignes par RecordBatch PyArrow (2^16). "
            "Dimensionné pour maximiser la résidence dans le cache L3 de la CPU "
            "tout en conservant un débit d'ingestion vectorisé optimal sans préemption du thread."
        ),
    )
    io_buffer_size_bytes: PositiveInt = Field(
        default=DEFAULT_IO_BUFFER_BYTES,
        description="Taille du tampon I/O disque/réseau (8 MiB) pour l'ingestion de flux IPC/Parquet.",
    )
    max_async_workers: PositiveInt = Field(
        default=DEFAULT_MAX_WORKERS,
        description="Nombre maximal de workers asynchrones dédiés au parsing et à la désérialisation.",
    )

    # -------------------------------------------------------------------------
    # FORMATS ET SÉRIALISATION
    # -------------------------------------------------------------------------
    default_timezone: str = Field(
        default="UTC",
        description="Fuseau horaire canonique pour l'ensemble des timestamps de microstructure (ex: 'UTC', 'America/New_York').",
    )
    parquet_compression_codec: Literal["ZSTD", "SNAPPY", "UNCOMPRESSED"] = Field(
        default="ZSTD",
        description="Algorithme de compression pour le stockage persistant Parquet.",
    )
    parquet_compression_level: int = Field(
        default=DEFAULT_PARQUET_COMPRESSION_LEVEL,
        ge=1,
        le=22,
        description="Niveau de compression ZSTD (borné strictement entre 1 et 22).",
    )
    enable_profiling: bool = Field(
        default=False,
        description="Active la collecte systématique des métriques de latence et d'allocation mémoire.",
    )

    # -------------------------------------------------------------------------
    # SEUILS ET PARAMÈTRES DES BARRES ALTERNATIVES
    # -------------------------------------------------------------------------
    default_volume_threshold: float = Field(
        default=DEFAULT_VOLUME_THRESHOLD,
        gt=0.0,
        description=(
            "Seuil de volume cumulatif (nombre de titres/lots) pour le déclenchement des Volume Bars. "
            "Calibré par défaut sur les actions liquides US (ex: S&P 500 Large Cap)."
        ),
    )
    default_dollar_threshold: float = Field(
        default=DEFAULT_DOLLAR_THRESHOLD,
        gt=0.0,
        description=(
            "Seuil de valeur monétaire cumulative ($1,000,000) pour le déclenchement des Dollar Bars. "
            "Permet d'échantillonner le marché uniformément par rapport à l'activité financière réaffectée."
        ),
    )
    imbalance_alpha_decay: float = Field(
        default=DEFAULT_ALPHA_DECAY,
        gt=0.0,
        lt=1.0,
        description=(
            "Facteur de lissage exponentiel (EWMA) pour la prédiction de l'imbalance attendue "
            "Theta_T dans les Imbalance Bars (López de Prado)."
        ),
    )

    # -------------------------------------------------------------------------
    # SYSTEM LOGGING
    # -------------------------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Niveau de sévérité du logging structuré.",
    )

    @field_validator("default_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        """
        Vérifie la validité de la chaîne de fuseau horaire par rapport à la base IANA via zoneinfo.
        """
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as err:
            raise ValueError(
                f"Fuseau horaire IANA invalide ou introuvable: '{value}'"
            ) from err
        return value

    @model_validator(mode="after")
    def validate_hardware_invariants(self) -> "IngestionConfig":
        """
        Validation stricte des contraintes matérielles et d'alignement mémoire au démarrage.
        """
        if self.memory_alignment_bytes < 32 or self.memory_alignment_bytes % 32 != 0:
            raise ValueError(
                "memory_alignment_bytes doit être un multiple de 32 octets supérieur ou égal à 32."
            )

        if (self.default_arrow_chunk_size & (self.default_arrow_chunk_size - 1)) != 0:
            raise ValueError(
                "default_arrow_chunk_size doit impérativement être une puissance de 2."
            )

        return self


@lru_cache(maxsize=1)
def get_config() -> IngestionConfig:
    """
    Factory mémoïsée retournant l'instance unique de configuration immuable.
    Garantit l'isolation du runtime et la facilité de surcharge lors des tests.
    """
    return IngestionConfig()
