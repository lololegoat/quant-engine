"""
Module: Pipeline ETL asynchrone pour l'historisation des prix de marché.
Auteur: Quant-CTO-Architect
Description: Extrait les séries temporelles OHLCV de Yahoo Finance, les valide,
             et les insère massivement par transactions atomiques dans PostgreSQL.
"""

import asyncio

from src.core.db_manager import DatabaseManager
from src.core.yahoo_collector import YahooFinanceCollector
from src.utils.logger_config import setup_global_logging

# Initialisation du logger
logger = setup_global_logging()


class PricesETLPipeline:
    """
    Pipeline ETL assurant le transport et la persistance des données OHLCV.
    """

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
        self.collector = YahooFinanceCollector()

    async def run_pipeline_for_ticker(self, ticker: str, period: str = "3mo") -> bool:
        """
        Exécute la chaîne ETL complète pour un ticker spécifique.
        1. [E]xtract : Récupération asynchrone des prix.
        2. [T]ransform : Nettoyage et formatage des enregistrements.
        3. [L]oad : Ingestion massive optimisée dans PostgreSQL.
        """
        ticker = ticker.upper()
        logger.info(f"Début du pipeline ETL Prix pour l'actif : {ticker}")

        # 1. EXTRACT
        raw_payloads = await self.collector.fetch_ohlcv(
            ticker, interval="1d", period=period
        )
        if not raw_payloads:
            logger.warning(
                f"Aucune donnée extraite pour {ticker}. Abandon du pipeline."
            )
            return False

        # 2. TRANSFORM
        # Préparation d'une liste de tuples pour l'insertion en bloc (bulk insert)
        # Structure de la table target: ticker, timestamp, open, high, low, close, adj_close, volume
        records_to_insert = []
        for p in raw_payloads:
            records_to_insert.append(
                (
                    p.ticker,
                    p.timestamp,
                    p.metrics["open"],
                    p.metrics["high"],
                    p.metrics["low"],
                    p.metrics["close"],
                    p.metrics["adj_close"],
                    p.metrics["volume"],
                )
            )

        logger.info(
            f"Transformation terminée. {len(records_to_insert)} bougies quotidiennes prêtes pour l'ingestion."
        )

        # 3. LOAD (Insertion massive optimisée avec gestion des conflits)
        pool = await self.db.connect()

        insert_query = """
        INSERT INTO daily_prices (ticker, timestamp, open, high, low, close, adj_close, volume)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        ON CONFLICT (ticker, timestamp) 
        DO UPDATE SET 
            open = EXCLUDED.open,
            high = EXCLUDED.high,
            low = EXCLUDED.low,
            close = EXCLUDED.close,
            adj_close = EXCLUDED.adj_close,
            volume = EXCLUDED.volume;
        """

        try:
            async with pool.acquire() as connection:
                async with connection.transaction():
                    # Utilisation de executemany de asyncpg pour un transfert d'octets ultra-rapide
                    await connection.executemany(insert_query, records_to_insert)

            logger.info(
                f"Incrémentation réussie de {len(records_to_insert)} lignes de prix en base pour {ticker}."
            )
            return True
        except Exception as e:
            logger.error(
                f"Échec critique du chargement (LOAD) en base de données pour {ticker} : {e!s}"
            )
            return False


if __name__ == "__main__":

    async def main():
        postgres_dsn = "postgresql://postgres:postgres@localhost:5432/postgres"
        db_manager = DatabaseManager(dsn=postgres_dsn)

        pipeline = PricesETLPipeline(db_manager)

        try:
            # 1. On s'assure d'abord que l'actif 'AAPL' est bien inscrit dans la table référentielle 'assets'
            # (Contrainte de clé étrangère obligatoire)
            await db_manager.initialize_schema()

            insert_asset_query = """
            INSERT INTO assets (ticker, name, sector, industry, cik)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (ticker) DO NOTHING;
            """
            await db_manager.execute_query(
                insert_asset_query,
                "AAPL",
                "Apple Inc.",
                "Technology",
                "Consumer Electronics",
                "0000320193",
            )

            # 2. Exécution du pipeline d'historisation de prix sur 3 mois
            success = await pipeline.run_pipeline_for_ticker("AAPL", period="3mo")

            # 3. Validation visuelle de l'ingestion
            if success:
                count_rows = await db_manager.fetch_query(
                    "SELECT COUNT(*) FROM daily_prices WHERE ticker = $1", "AAPL"
                )
                sample_rows = await db_manager.fetch_query(
                    "SELECT timestamp, close, volume FROM daily_prices WHERE ticker = $1 ORDER BY timestamp DESC LIMIT 3",
                    "AAPL",
                )

                print("\n--- DIAGNOSTIC DE VALIDATION PIPELINE ETL PRIX ---")
                print(
                    f"Nombre total de lignes insérées en base : {count_rows[0]['count']}"
                )
                print("Dernières lignes insérées (Lecture SQL directe) :")
                for row in sample_rows:
                    print(
                        f"  * Date: {row['timestamp'].strftime('%Y-%m-%d')} | Clôture: {row['close']}$ | Volume: {row['volume']}"
                    )
                print("--------------------------------------------------\n")
            else:
                print("\n[ERREUR] Échec de l'ingestion du pipeline.\n")

        finally:
            await db_manager.disconnect()

    asyncio.run(main())
