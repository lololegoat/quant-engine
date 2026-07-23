"""
Module: Moteur de nettoyage statistique glissant (Rolling Z-Score) et ingestion de masse.
Auteur: Quant-CTO-Architect
Description: Calcule des métriques mobiles pour éviter le look-ahead bias, détecte les anomalies
             de flux (spikes) sur de grands volumes de données et filtre l'effet d'écho.
"""

import asyncio
from typing import Any

import numpy as np

from src.core.db_manager import DatabaseManager
from src.core.etl_prices import PricesETLPipeline
from src.utils.logger_config import setup_global_logging

# Initialisation du logger
logger = setup_global_logging()


class MarketDataCleanser:
    """
    Analyseur statistique de niveau production pour la détection d'outliers temporels.
    """

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    async def fetch_prices_vector(self, ticker: str) -> list[dict[str, Any]]:
        """
        Extrait l'historique complet disponible pour un actif donné.
        """
        query = """
        SELECT id, timestamp, open, high, low, close, volume 
        FROM daily_prices 
        WHERE ticker = $1 
        ORDER BY timestamp ASC;
        """
        rows = await self.db.fetch_query(query, ticker.upper())
        return [dict(row) for row in rows]

    def detect_price_spikes_rolling(
        self, prices: list[dict[str, Any]], window: int = 20, z_threshold: float = 3.0
    ) -> list[dict[str, Any]]:
        """
        Détecte les anomalies de flux en utilisant une fenêtre glissante (Rolling Window)
        sur les rendements pour éliminer tout Look-ahead Bias.
        """
        if len(prices) <= window + 1:
            logger.warning(
                f"Historique insuffisant pour une fenêtre glissante de {window}."
            )
            return []

        close_prices = np.array([p["close"] for p in prices], dtype=float)
        returns = np.diff(close_prices) / close_prices[:-1]

        anomalies = []

        # Parcours de la série en utilisant uniquement le passé pour calculer la distribution
        for i in range(window, len(returns)):
            # Fenêtre historique stricte excluant la donnée testée (index i)
            historical_window = returns[i - window : i]

            rolling_mean = np.mean(historical_window)
            rolling_std = np.std(historical_window)

            if rolling_std == 0:
                continue

            # Calcul du Z-Score pour le rendement actuel (i)
            current_return = returns[i]
            z_score = abs(current_return - rolling_mean) / rolling_std

            if z_score > z_threshold:
                target_idx = i + 1  # Alignement avec le vecteur d'origine des prix

                # Gestion de l'effet d'écho : si la bougie précédente était déjà une anomalie inverse,
                # on valide s'il s'agit d'un retour à la normale (correction du spike initial)
                is_echo = False
                if anomalies and (anomalies[-1]["id"] == prices[target_idx - 1]["id"]):
                    # Si le rendement actuel compense significativement le rendement précédent
                    prev_return = anomalies[-1]["daily_return"]
                    if np.sign(current_return) != np.sign(prev_return):
                        is_echo = True

                anomalies.append(
                    {
                        "id": prices[target_idx]["id"],
                        "timestamp": prices[target_idx]["timestamp"],
                        "price_before": prices[target_idx - 1]["close"],
                        "price_anomaly": prices[target_idx]["close"],
                        "daily_return": float(current_return),
                        "z_score": float(z_score),
                        "is_echo": is_echo,
                    }
                )

        return anomalies


if __name__ == "__main__":

    async def main():
        postgres_dsn = "postgresql://postgres:postgres@localhost:5432/postgres"
        db_manager = DatabaseManager(dsn=postgres_dsn)

        # 1. PASSER À L'ÉCHELLE : Extraction de 5 ans de données (Période massive)
        print(
            "[ETL] Lancement d'une extraction de masse (5 ANS) sur AAPL pour alimenter la base..."
        )
        etl = PricesETLPipeline(db_manager)
        await etl.run_pipeline_for_ticker("AAPL", period="5y")

        # 2. CHARGEMENT DU VECTEUR DE DONNÉES DE MASSE
        cleanser = MarketDataCleanser(db_manager)
        market_data = await cleanser.fetch_prices_vector("AAPL")
        total_data_points = len(market_data)
        print(
            f"[INFO] Nombre de bougies réelles extraites de la base de données : {total_data_points}"
        )

        if total_data_points < 100:
            print("[ERREUR] Échec du chargement de volume historique.")
            await db_manager.disconnect()
            return

        # 3. INJECTION DE L'ANOMALIE ARTIFICIELLE + EFFET D'ÉCHO EN MILIEU DE SÉRIE
        idx_fake = total_data_points // 2
        original_price = market_data[idx_fake]["close"]

        print(
            f"[TEST] Injection d'un Flash Crash artificiel à l'index {idx_fake} (Date: {market_data[idx_fake]['timestamp'].strftime('%Y-%m-%d')})"
        )
        market_data[idx_fake]["close"] = original_price * 0.4  # Chute brutale de 60%

        # 4. EXÉCUTION DE L'ALGORITHME ROLLING WINDOW
        # Fenêtre glissante de 30 jours, Seuil de Z-Score strict de 4.0 (standard de fonds)
        anomalies = cleanser.detect_price_spikes_rolling(
            market_data, window=30, z_threshold=4.0
        )

        print("\n--- DIAGNOSTIC DE NETTOYAGE PROFESSIONNEL EN FENÊTRE GLISSANTE ---")
        print(f"Total points analysés : {total_data_points} jours de cotations.")
        print(f"Anomalies repérées : {len(anomalies)}")
        print("-" * 75)

        for a in anomalies:
            echo_tag = (
                "[ÉCHO / RETOUR À LA NORMALE]"
                if a["is_echo"]
                else "[CRASH INITIAL / SPIKE]"
            )
            print(
                f"⚠️ FILTRE {echo_tag} | Date : {a['timestamp'].strftime('%Y-%m-%d')}"
            )
            print(
                f"  * Prix : {a['price_before']:.2f}$ -> {a['price_anomaly']:.2f}$ | Rendement : {a['daily_return']*100:.2f}%"
            )
            print(f"  * Rolling Z-Score : {a['z_score']:.2f}")
            print("-" * 75)

        await db_manager.disconnect()

    asyncio.run(main())
