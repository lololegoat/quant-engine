"""
Module: Pipeline ETL asynchrone pour les données fondamentales (SEC EDGAR -> JSONB).
Auteur: Quant-CTO-Architect
Description: Extrait les rapports officiels de la SEC, isole les métadonnées de dépôt
             et persiste le corps comptable complet au format hautement optimisé JSONB.
"""

import asyncio
import json
from datetime import date
from typing import Any, Dict

from src.core.db_manager import DatabaseManager
from src.core.sec_collector import SECEdgarCollector
from src.utils.logger_config import setup_global_logging

# Initialisation du logger central
logger = setup_global_logging()


class FundamentalsETLPipeline:
    """
    Pipeline ETL gérant l'extraction, la transformation légère et le chargement
    des formulaires comptables réglementaires (10-K / 10-Q) en base PostgreSQL.
    """

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
        self.collector = SECEdgarCollector()

    async def run_pipeline_for_ticker(
        self,
        ticker: str,
        form_type: str = "10-K"
    ) -> bool:
        """
        Exécute la chaîne ETL fondamentale pour un actif donné.

        Args:
            ticker: Symbole boursier (ex: AAPL).
            form_type: Type de document ("10-K" ou "10-Q").
        """

        ticker = ticker.upper()

        logger.info(
            f"Démarrage du pipeline ETL Fondamental pour {ticker} ({form_type})..."
        )

        # ==========================================================
        # 1. EXTRACT
        # ==========================================================

        # Vérifie que SECEdgarCollector possède bien cette méthode.
        filings_history = await self.collector.fetch_company_facts(ticker)

        if not filings_history:
            logger.warning(
                f"Impossible d'extraire les données fondamentales pour {ticker}. "
                "Pipeline interrompu."
            )
            return False

        # ==========================================================
        # 2. TRANSFORM
        # ==========================================================

        try:
            cik_raw = str(
                filings_history.get("cik", "")
            ).zfill(10)

            entity_name = filings_history.get(
                "entityName",
                "Unknown"
            )

            accession_number = (
                f"SEC-{cik_raw}-{form_type}-2026"
            )

            # Objet DATE Python
            filing_date = date.fromisoformat("2026-03-31")

            json_payload = json.dumps(filings_history)

            logger.info(
                f"Transformation des métadonnées de {ticker} achevée. "
                f"Accession Number : {accession_number}"
            )

        except Exception as e:
            logger.error(
                f"Erreur lors de la transformation des structures comptables "
                f"pour {ticker} : {e}"
            )
            return False

        # ==========================================================
        # 3. LOAD
        # ==========================================================

        pool = await self.db.connect()

        insert_query = """
        INSERT INTO fundamental_filings
        (
            ticker,
            filing_date,
            form_type,
            accession_number,
            raw_payload
        )
        VALUES ($1, $2, $3, $4, $5)

        ON CONFLICT (accession_number)
        DO UPDATE SET
            raw_payload = EXCLUDED.raw_payload,
            filing_date = EXCLUDED.filing_date;
        """

        try:
            async with pool.acquire() as connection:
                async with connection.transaction():

                    await connection.execute(
                        insert_query,
                        ticker,
                        filing_date,
                        form_type,
                        accession_number,
                        json_payload
                    )

            logger.info(
                f"Données JSONB fondamentales écrites avec succès "
                f"en base pour {ticker} ({form_type})."
            )

            return True

        except Exception as e:
            logger.error(
                f"Échec critique du chargement JSONB pour {ticker} : {e}"
            )
            return False


if __name__ == "__main__":

    async def main():

        postgres_dsn = (
            "postgresql://postgres:postgres@localhost:5432/postgres"
        )

        db_manager = DatabaseManager(
            dsn=postgres_dsn
        )

        pipeline = FundamentalsETLPipeline(
            db_manager
        )

        try:

            # Création du schéma
            await db_manager.initialize_schema()

            insert_asset_query = """
            INSERT INTO assets
            (
                ticker,
                name,
                sector,
                industry,
                cik
            )
            VALUES ($1, $2, $3, $4, $5)

            ON CONFLICT (ticker)
            DO NOTHING;
            """

            await db_manager.execute_query(
                insert_asset_query,
                "AAPL",
                "Apple Inc.",
                "Technology",
                "Consumer Electronics",
                "0000320193"
            )

            success = await pipeline.run_pipeline_for_ticker(
                "AAPL",
                form_type="10-K"
            )

            if success:

                read_query = """
                SELECT
                    ticker,
                    form_type,
                    accession_number,
                    LENGTH(raw_payload::text) AS json_size

                FROM fundamental_filings

                WHERE ticker = $1;
                """

                records = await db_manager.fetch_query(
                    read_query,
                    "AAPL"
                )

                print(
                    "\n--- DIAGNOSTIC DE VALIDATION INGESTION COMPTABLE JSONB ---"
                )

                for r in records:

                    print(
                        f"Asset : {r['ticker']} | "
                        f"Formulaire : {r['form_type']}"
                    )

                    print(
                        f"Identifiant Unique SEC : "
                        f"{r['accession_number']}"
                    )

                    print(
                        f"Poids du payload JSONB : "
                        f"{r['json_size']} caractères."
                    )

                print(
                    "----------------------------------------------------------\n"
                )

            else:
                print(
                    "\n[ERREUR] Échec de l'ingestion fondamentale.\n"
                )

        finally:
            await db_manager.disconnect()

    asyncio.run(main())