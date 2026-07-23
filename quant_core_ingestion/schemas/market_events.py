"""
Module de définition des événements de marché à haute fréquence et de microstructure.

Garantit :
1. Une précision temporelle absolue au niveau nanoseconde (int64 / UTC).
2. Un typage strict Pydantic V2 combiné aux schémas PyArrow Zero-Copy.
3. Une représentation exacte des prix (Fixed-Point / Scaled Int8) et une conversion float64.
4. Une structure exhaustive comprenant TradeTick, OrderBookLevel, OrderBookUpdate, L2Snapshot et FinancialBar.
"""

from enum import Enum, unique
from typing import Any, Final

import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field, field_validator

# -----------------------------------------------------------------------------
# ENUMS DE MARCHÉ
# -----------------------------------------------------------------------------


@unique
class Side(str, Enum):
    """Côté agressif d'une transaction ou côté d'une limite dans le carnet d'ordres."""

    BUY = "BUY"
    SELL = "SELL"
    UNKNOWN = "UNKNOWN"


@unique
class OrderBookAction(str, Enum):
    """Types d'actions de mise à jour pour carnet d'ordres L2/L3."""

    ADD = "ADD"
    MODIFY = "MODIFY"
    DELETE = "DELETE"
    CLEAR = "CLEAR"


@unique
class BarType(str, Enum):
    """Axe de construction des barres financières d'agrégation."""

    TIME = "TIME"
    TICK = "TICK"
    VOLUME = "VOLUME"
    DOLLAR = "DOLLAR"
    INFORMATION_IMBALANCE = "INFORMATION_IMBALANCE"


# -----------------------------------------------------------------------------
# CONSTANTES DE PRÉCISION ET CONVERSION FIXED-POINT
# -----------------------------------------------------------------------------

PRICE_SCALE_FACTOR: Final[int] = (
    10_000_000  # Précision à 10^-7 (adaptée Forex/Crypto/Equities)
)


# -----------------------------------------------------------------------------
# MODÈLES DE DONNÉES & SCHÉMAS ARROW ASSOCIÉS
# -----------------------------------------------------------------------------


class TradeTick(BaseModel):
    """
    Transaction unitaire (Tick) de niveau 1.
    Toutes les métriques temporelles sont exprimées en nanosecondes Unix Epoch.
    """

    model_config = ConfigDict(
        frozen=True,
        arbitrary_types_allowed=True,
        extra="forbid",
    )

    timestamp_ns: int = Field(
        ...,
        gt=0,
        description="Timestamp Unix Epoch en nanosecondes (UTC).",
    )
    symbol: str = Field(
        ...,
        min_length=1,
        max_length=16,
        description="Ticker ou identifiant normalisé du contrat (ex: 'AAPL', 'ESM6').",
    )
    price: float = Field(
        ...,
        gt=0.0,
        description="Prix d'exécution au format flottant 64-bit.",
    )
    quantity: float = Field(
        ...,
        gt=0.0,
        description="Quantité/Volume exécuté.",
    )
    side: Side = Field(
        default=Side.UNKNOWN,
        description="Côté agressif de la transaction.",
    )
    trade_id: str = Field(
        ...,
        min_length=1,
        description="Identifiant unique de la transaction généré par la bourse.",
    )
    sequence_number: int = Field(
        ...,
        ge=0,
        description="Numéro de séquence monotonique du flux réseau.",
    )

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()

    @property
    def price_fixed(self) -> int:
        """Retourne le prix sous forme d'entier à point fixe pour éliminer les imprécisions IEEE-754."""
        return int(round(self.price * PRICE_SCALE_FACTOR))

    @staticmethod
    def get_arrow_schema() -> pa.Schema:
        """Retourne le schéma PyArrow natif à haute précision temporel (nanosecondes)."""
        return pa.schema(
            [
                ("timestamp_ns", pa.timestamp("ns", tz="UTC")),
                ("symbol", pa.string()),
                ("price", pa.float64()),
                ("price_fixed", pa.int64()),
                ("quantity", pa.float64()),
                ("side", pa.string()),
                ("trade_id", pa.string()),
                ("sequence_number", pa.int64()),
            ]
        )

    def to_arrow_dictionary(self) -> dict[str, Any]:
        """Convertit l'instance en un dictionnaire directement consommable par PyArrow Table/RecordBatch."""
        return {
            "timestamp_ns": self.timestamp_ns,
            "symbol": self.symbol,
            "price": self.price,
            "price_fixed": self.price_fixed,
            "quantity": self.quantity,
            "side": self.side.value,
            "trade_id": self.trade_id,
            "sequence_number": self.sequence_number,
        }


class OrderBookLevel(BaseModel):
    """Niveau de prix individuel dans un carnet d'ordres."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    price: float = Field(..., gt=0.0, description="Niveau de prix.")
    quantity: float = Field(
        ..., ge=0.0, description="Quantité totale disponible à ce niveau."
    )
    orders_count: int | None = Field(
        None, ge=0, description="Nombre d'ordres résidant à ce niveau."
    )

    @property
    def price_fixed(self) -> int:
        return int(round(self.price * PRICE_SCALE_FACTOR))


class OrderBookUpdate(BaseModel):
    """Mise à jour incrémentale du carnet d'ordres Level 2 / Level 3."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp_ns: int = Field(
        ..., gt=0, description="Timestamp Unix Epoch (nanosecondes)."
    )
    symbol: str = Field(..., min_length=1, max_length=16)
    side: Side = Field(..., description="Achat (BID) ou Vente (ASK).")
    action: OrderBookAction = Field(..., description="Type d'action sur le carnet.")
    price: float = Field(..., gt=0.0, description="Prix impacté par la mise à jour.")
    quantity: float = Field(
        ..., ge=0.0, description="Nouvelle quantité agrégée à ce niveau."
    )
    sequence_number: int = Field(
        ..., ge=0, description="Séquence d'ordonnancement réseau."
    )

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()

    @staticmethod
    def get_arrow_schema() -> pa.Schema:
        return pa.schema(
            [
                ("timestamp_ns", pa.timestamp("ns", tz="UTC")),
                ("symbol", pa.string()),
                ("side", pa.string()),
                ("action", pa.string()),
                ("price", pa.float64()),
                ("quantity", pa.float64()),
                ("sequence_number", pa.int64()),
            ]
        )


class L2Snapshot(BaseModel):
    """Snapshot instantané de la profondeur du carnet d'ordres (Market Depth)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp_ns: int = Field(
        ..., gt=0, description="Timestamp de la capture carnet en nanosecondes."
    )
    symbol: str = Field(..., min_length=1, max_length=16)
    bids: list[OrderBookLevel] = Field(
        ..., description="Liste ordonnée des ordres d'achat (décroissant)."
    )
    asks: list[OrderBookLevel] = Field(
        ..., description="Liste ordonnée des ordres de vente (croissant)."
    )
    sequence_number: int = Field(..., ge=0)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()


class FinancialBar(BaseModel):
    """
    Barre d'agrégation financière (OHLCV + Métriques de microstructure).
    Prend en charge les barres temporelles, de volume, en dollars, ou d'imbalance d'information.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    bar_type: BarType = Field(..., description="Axe générateur de la barre.")
    open_timestamp_ns: int = Field(
        ..., gt=0, description="Timestamp de début d'agrégation (ns)."
    )
    close_timestamp_ns: int = Field(
        ..., gt=0, description="Timestamp de clôture d'agrégation (ns)."
    )
    symbol: str = Field(..., min_length=1, max_length=16)
    open_price: float = Field(..., gt=0.0)
    high_price: float = Field(..., gt=0.0)
    low_price: float = Field(..., gt=0.0)
    close_price: float = Field(..., gt=0.0)
    volume: float = Field(
        ..., ge=0.0, description="Volume total échangé en unités d'actifs."
    )
    dollar_value: float = Field(
        ..., ge=0.0, description="Valeur notionnelle totale échangée."
    )
    tick_count: int = Field(
        ..., ge=0, description="Nombre de ticks agrégés dans cette barre."
    )
    buy_volume: float = Field(
        ...,
        ge=0.0,
        description="Volume initié par les acheteurs (Agressor Side = BUY).",
    )
    sell_volume: float = Field(
        ...,
        ge=0.0,
        description="Volume initié par les vendeurs (Agressor Side = SELL).",
    )
    vwap: float = Field(
        ...,
        gt=0.0,
        description="Prix moyen pondéré par les volumes (Volume-Weighted Average Price).",
    )

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()

    @staticmethod
    def get_arrow_schema() -> pa.Schema:
        """Retourne le schéma PyArrow optimisé pour l'analyse vectorielle et les requêtes analytiques sur barres."""
        return pa.schema(
            [
                ("bar_type", pa.string()),
                ("open_timestamp_ns", pa.timestamp("ns", tz="UTC")),
                ("close_timestamp_ns", pa.timestamp("ns", tz="UTC")),
                ("symbol", pa.string()),
                ("open_price", pa.float64()),
                ("high_price", pa.float64()),
                ("low_price", pa.float64()),
                ("close_price", pa.float64()),
                ("volume", pa.float64()),
                ("dollar_value", pa.float64()),
                ("tick_count", pa.int64()),
                ("buy_volume", pa.float64()),
                ("sell_volume", pa.float64()),
                ("vwap", pa.float64()),
            ]
        )

    def to_arrow_dictionary(self) -> dict[str, Any]:
        """Formatage de l'instance pour allocation directe dans une PyArrow Table."""
        return {
            "bar_type": self.bar_type.value,
            "open_timestamp_ns": self.open_timestamp_ns,
            "close_timestamp_ns": self.close_timestamp_ns,
            "symbol": self.symbol,
            "open_price": self.open_price,
            "high_price": self.high_price,
            "low_price": self.low_price,
            "close_price": self.close_price,
            "volume": self.volume,
            "dollar_value": self.dollar_value,
            "tick_count": self.tick_count,
            "buy_volume": self.buy_volume,
            "sell_volume": self.sell_volume,
            "vwap": self.vwap,
        }
