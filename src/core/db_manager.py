"""
Module: Gestionnaire de persistance asynchrone PostgreSQL.
Auteur: Quant-CTO-Architect
Description: Gère le cycle de vie de la base de données du fonds (connexion,
             création des schémas relationnels et requêtes asynchrones rapides).
"""

import asyncio

import asyncpg

from src.utils.logger_config import setup_global_logging

# Initialisation du logger
logger = setup_global_logging()


class DatabaseManager:
    """
    Gestionnaire asynchrone pour la base de données PostgreSQL du fonds quantitatif.
    """

    def __init__(self, dsn: str):
        """
        Initialise le gestionnaire avec la chaîne de connexion (DSN).
        Exemple de DSN : "postgresql://quant_user:quant_password@localhost:5432/quant_db"
        """
        self.dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> asyncpg.Pool:
        """
        Crée un pool de connexions asynchrones réutilisable et résilient.
        """
        if self._pool is None:
            try:
                logger.info(
                    "Tentative de connexion au pool de base de données PostgreSQL..."
                )
                self._pool = await asyncpg.create_pool(
                    self.dsn, min_size=2, max_size=10
                )
                logger.info("Pool de connexions PostgreSQL initialisé avec succès.")
            except Exception as e:
                logger.critical(
                    f"Impossible de se connecter à PostgreSQL via le DSN fourni : {e!s}"
                )
                raise e
        return self._pool

    async def disconnect(self):
        """
        Ferme proprement le pool de connexions à la fermeture du programme.
        """
        if self._pool:
            logger.info("Fermeture du pool de connexions PostgreSQL...")
            await self._pool.close()
            self._pool = None
            logger.info("Connexions PostgreSQL fermées.")

    async def execute_query(self, query: str, *args) -> str:
        """
        Exécute une requête SQL de modification (INSERT, UPDATE, DELETE).
        """
        pool = await self.connect()
        async with pool.acquire() as connection, connection.transaction():
            return await connection.execute(query, *args)

    async def fetch_query(self, query: str, *args) -> list:
        """
        Exécute une requête SQL de lecture et retourne les lignes obtenues.
        """
        pool = await self.connect()
        async with pool.acquire() as connection:
            return await connection.fetch(query, *args)

    async def initialize_schema(self):
        """
        Déploie la structure relationnelle de la base de données.
        Garantit l'intégrité des données financières et accélère les accès temporels par indexation.
        """
        schema_query = """
        -- 1. Table de référentiel des actifs
        CREATE TABLE IF NOT EXISTS assets (
            ticker VARCHAR(12) PRIMARY KEY,
            name VARCHAR(100),
            sector VARCHAR(50),
            industry VARCHAR(100),
            cik VARCHAR(10) UNIQUE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );

        -- 2. Table des séries temporelles de prix quotidiens (OHLCV)
        CREATE TABLE IF NOT EXISTS daily_prices (
            id BIGSERIAL PRIMARY KEY,
            ticker VARCHAR(12) NOT NULL REFERENCES assets(ticker) ON DELETE CASCADE,
            timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
            open DOUBLE PRECISION NOT NULL,
            high DOUBLE PRECISION NOT NULL,
            low DOUBLE PRECISION NOT NULL,
            close DOUBLE PRECISION NOT NULL,
            adj_close DOUBLE PRECISION NOT NULL,
            volume BIGINT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT unique_ticker_price_timestamp UNIQUE (ticker, timestamp)
        );

        -- Indexation composite pour accélérer drastiquement les requêtes temporelles de backtesting
        CREATE INDEX IF NOT EXISTS idx_daily_prices_ticker_timestamp 
        ON daily_prices (ticker, timestamp DESC);

        -- 3. Table d'historisation des rapports fondamentaux (SEC EDGAR)
        CREATE TABLE IF NOT EXISTS fundamental_filings (
            id BIGSERIAL PRIMARY KEY,
            ticker VARCHAR(12) NOT NULL REFERENCES assets(ticker) ON DELETE CASCADE,
            filing_date DATE NOT NULL,
            form_type VARCHAR(10) NOT NULL, -- 10-K, 10-Q, 8-K etc.
            accession_number VARCHAR(30) UNIQUE NOT NULL,
            raw_payload JSONB,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );

        -- Indexation sur les dates de dépôt pour éviter le Look-ahead Bias
        CREATE INDEX IF NOT EXISTS idx_fundamental_filings_ticker_date 
        ON fundamental_filings (ticker, filing_date DESC);
        """
        logger.info("Déploiement du schéma SQL de production...")
        await self.execute_query(schema_query)
        logger.info(
            "Schéma SQL initialisé avec succès (assets, daily_prices, fundamental_filings)."
        )


if __name__ == "__main__":

    async def main():
        # DSN par défaut pour un PostgreSQL local ou Docker standard.
        # Ajuste ces identifiants si tu as configuré un mot de passe ou un port différent.
        postgres_dsn = "postgresql://postgres:postgres@localhost:5432/postgres"

        db_manager = DatabaseManager(dsn=postgres_dsn)

        try:
            # 1. Connexion et création des schémas
            await db_manager.initialize_schema()

            # 2. Test d'insertion d'un actif factice pour valider l'écriture
            insert_asset_query = """
            INSERT INTO assets (ticker, name, sector, industry, cik)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (ticker) DO UPDATE 
            SET name = EXCLUDED.name;
            """
            await db_manager.execute_query(
                insert_asset_query,
                "AAPL",
                "Apple Inc.",
                "Technology",
                "Consumer Electronics",
                "0000320193",
            )
            print(
                "\n[DIAGNOSTIC] Actif inséré ou mis à jour avec succès en base de données."
            )

            # 3. Test de lecture
            rows = await db_manager.fetch_query(
                "SELECT * FROM assets WHERE ticker = $1", "AAPL"
            )
            print("[DIAGNOSTIC] Contenu récupéré en base pour AAPL :")
            for row in rows:
                print(dict(row))
            print("-" * 50)

        except Exception as e:
            print(
                f"\n[ERREUR] Impossible de valider le schéma de base de données : {e!s}"
            )
            print(
                "Astuce : Assure-toi que PostgreSQL est démarré et accessible avec les identifiants fournis.\n"
            )
        finally:
            await db_manager.disconnect()

    asyncio.run(main())
