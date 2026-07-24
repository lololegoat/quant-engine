"""
Moteur d'agrégation de ticks en barres financières avancées.

Prend en charge :
1. Barres Temporelles (Time Bars) à résolutions fixes.
2. Barres de Volume (Volume Bars) basées sur l'accumulation de taille des transactions.
3. Barres Notionnelles / Dollar (Dollar Bars) basées sur la valeur $P \times Q$.
4. Barres d'Imbalance de Ticks/Volume (Tick/Volume Imbalance Bars) via la règle de Tick (Tick Rule).

Invariants :
- Calcul déterministe du VWAP et des volumes d'initiation Achat/Vente sans perte de précision.
- Aucun calcul approximatif : conservation stricte des timestamps nanosecondes (UTC).
- Génération directe de modèles FinancialBar consommables par ArrowBufferPool.
"""

import math

from quant_core_ingestion.schemas.market_events import (
    BarType,
    FinancialBar,
    Side,
    TradeTick,
)


class TickBarBuilder:
    """
    Générateur d'agrégation étatiste pour la construction de barres financières.

    Supporte le traitement en flux continu (Streaming Tick-by-Tick) avec accumulation
    mémoire à footprint minimal.
    """

    def __init__(
        self,
        symbol: str,
        bar_type: BarType,
        threshold: float,
    ) -> None:
        """
        Initialise l'accumulateur d'événements pour un symbole et une métrique cibles.

        Args:
            symbol: Ticker normalisé du contrat ou de l'actif.
            bar_type: Type de barre générée (TIME, VOLUME, DOLLAR, INFORMATION_IMBALANCE).
            threshold: Seuil de déclenchement de clôture de la barre (ex: volume, valeur notionnelle, intervalle ns).

        Raises:
            ValueError: Si le seuil est inférieur ou égal à zéro.
        """
        if threshold <= 0.0:
            raise ValueError(
                f"Le seuil de construction de barre doit être strictement positif. Recu : {threshold}"
            )

        self.symbol: str = symbol.strip().upper()
        self.bar_type: BarType = bar_type
        self.threshold: float = threshold

        # État interne d'agrégation pour la barre en cours
        self._reset_state()

        # État persistent pour la Tick Rule (López de Prado) : b_t = b_{t-1} si delta_P = 0
        self._last_price: float | None = None
        self._last_side_sign: float = (
            1.0  # +1.0 (BUY) par défaut si indéterminé au départ
        )

    def _reset_state(self) -> None:
        """Réinitialise les accumulateurs pour le démarrage d'une nouvelle barre."""
        self._open_timestamp_ns: int | None = None
        self._close_timestamp_ns: int | None = None
        self._open_price: float | None = None
        self._high_price: float = -math.inf
        self._low_price: float = math.inf
        self._close_price: float | None = None
        self._volume: float = 0.0
        self._dollar_value: float = 0.0
        self._tick_count: int = 0
        self._buy_volume: float = 0.0
        self._sell_volume: float = 0.0
        self._imbalance_accumulator: float = 0.0

    def process_tick(self, tick: TradeTick) -> FinancialBar | None:
        """
        Ingère un tick unitaire, met à jour l'état interne et retourne une barre complète si le seuil est franchi.

        Args:
            tick: Transaction unitaire validée.

        Returns:
            Optional[FinancialBar]: Instance de FinancialBar si la barre est scellée, sinon None.

        Raises:
            ValueError: Si le symbole du tick ne correspond pas au symbole configuré.
        """
        if tick.symbol != self.symbol:
            raise ValueError(
                f"Incohérence de symbole : attendu '{self.symbol}', reçu '{tick.symbol}'."
            )

        price = tick.price
        qty = tick.quantity
        notional = price * qty
        ts_ns = tick.timestamp_ns

        # Détermination du côté agressif via la Tick Rule si Side est UNKNOWN
        side_sign = self._resolve_tick_side(price, tick.side)

        # Initialisation du timestamp d'ouverture pour la première transaction de la barre
        if self._open_timestamp_ns is None:
            self._open_timestamp_ns = ts_ns
            self._open_price = price

        # Mise à jour des invariants OHLCV
        self._high_price = max(self._high_price, price)
        self._low_price = min(self._low_price, price)
        self._close_price = price
        self._close_timestamp_ns = ts_ns

        self._volume += qty
        self._dollar_value += notional
        self._tick_count += 1

        if side_sign > 0.0:
            self._buy_volume += qty
        else:
            self._sell_volume += qty

        self._imbalance_accumulator += side_sign * (
            qty if self.bar_type == BarType.INFORMATION_IMBALANCE else 1.0
        )

        # Évaluation de la condition de clôture selon le type de barre
        is_complete = False

        if self.bar_type == BarType.TICK:
            is_complete = self._tick_count >= int(self.threshold)
        elif self.bar_type == BarType.VOLUME:
            is_complete = self._volume >= self.threshold
        elif self.bar_type == BarType.DOLLAR:
            is_complete = self._dollar_value >= self.threshold
        elif self.bar_type == BarType.TIME:
            is_complete = (ts_ns - self._open_timestamp_ns) >= int(self.threshold)
        elif self.bar_type == BarType.INFORMATION_IMBALANCE:
            is_complete = abs(self._imbalance_accumulator) >= self.threshold

        if is_complete:
            completed_bar = self._emit_bar()
            self._reset_state()
            return completed_bar

        return None

    def _resolve_tick_side(self, current_price: float, side: Side) -> float:
        """
        Détermine la polarité de la transaction (+1.0 pour BUY, -1.0 pour SELL).
        Applique la Tick Rule algorithmique en cas d'absence d'information de côté agressif :
        b_t = sign(P_t - P_{t-1}) si P_t != P_{t-1} sinon b_{t-1}.
        """
        if side == Side.BUY:
            self._last_side_sign = 1.0
        elif side == Side.SELL:
            self._last_side_sign = -1.0
        else:
            # Application de la Tick Rule
            if self._last_price is not None:
                delta_p = current_price - self._last_price
                if delta_p > 0.0:
                    self._last_side_sign = 1.0
                elif delta_p < 0.0:
                    self._last_side_sign = -1.0
                # Si delta_p == 0, on conserve self._last_side_sign (mémorisation de la tendance)
            # Si pas de _last_price, on conserve le défaut (+1.0)

        self._last_price = current_price
        return self._last_side_sign

    def _emit_bar(self) -> FinancialBar:
        """
        Construit et valide l'objet immuable FinancialBar à la clôture du sous-intervalle.
        """
        if (
            self._open_timestamp_ns is None
            or self._close_timestamp_ns is None
            or self._open_price is None
            or self._close_price is None
        ):
            raise RuntimeError(
                "Tentative d'émission d'une barre avec un état interne inconsistant."
            )

        vwap = (
            self._dollar_value / self._volume
            if self._volume > 0.0
            else self._close_price
        )

        return FinancialBar(
            bar_type=self.bar_type,
            open_timestamp_ns=self._open_timestamp_ns,
            close_timestamp_ns=self._close_timestamp_ns,
            symbol=self.symbol,
            open_price=self._open_price,
            high_price=self._high_price,
            low_price=self._low_price,
            close_price=self._close_price,
            volume=self._volume,
            dollar_value=self._dollar_value,
            tick_count=self._tick_count,
            buy_volume=self._buy_volume,
            sell_volume=self._sell_volume,
            vwap=vwap,
        )
