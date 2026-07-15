import os
import sys
import logging
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
)
logger = logging.getLogger(__name__)


class DatabaseConnectionTester:
    """
    Valide la connexion PostgreSQL ainsi que les opérations
    de lecture/écriture sur la base de données.
    """

    def __init__(self) -> None:
        # Racine du projet
        self.root_dir = Path(__file__).resolve().parents[2]
        self.env_path = self.root_dir / "config" / ".env"

        if self.env_path.exists():
            load_dotenv(dotenv_path=self.env_path)
            logger.info("Configuration d'environnement chargée.")
        else:
            logger.warning("Fichier config/.env introuvable.")

        self.host = os.getenv("DB_HOST", "127.0.0.1")
        self.port = int(os.getenv("DB_PORT", "5432"))
        self.database = os.getenv("DB_NAME")
        self.user = os.getenv("DB_USER")
        self.password = os.getenv("DB_PASSWORD")

    def run(self) -> bool:
        """
        Teste la connexion, l'écriture, la lecture et le nettoyage.
        """
        connection = None
        cursor = None

        try:
            logger.info("Tentative de connexion à PostgreSQL...")

            connection = psycopg2.connect(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                connect_timeout=5,
            )

            cursor = connection.cursor()

            logger.info("Connexion réussie.")

            cursor.execute("SELECT version();")
            version = cursor.fetchone()[0]
            logger.info(f"Version PostgreSQL : {version}")

            logger.info("Création de la table de test...")

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS system_heartbeat (
                    id SERIAL PRIMARY KEY,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    status VARCHAR(50) NOT NULL
                );
                """
            )

            cursor.execute(
                """
                INSERT INTO system_heartbeat(status)
                VALUES (%s)
                RETURNING id, timestamp;
                """,
                ("ONLINE_HEARTBEAT",),
            )

            row_id, timestamp = cursor.fetchone()

            logger.info(
                f"Écriture réussie : id={row_id}, timestamp={timestamp}"
            )

            cursor.execute(
                """
                SELECT status
                FROM system_heartbeat
                WHERE id = %s;
                """,
                (row_id,),
            )

            status = cursor.fetchone()[0]

            logger.info(f"Lecture réussie : {status}")

            cursor.execute("DROP TABLE system_heartbeat;")

            connection.commit()

            logger.info("Nettoyage terminé.")

            return True

        except Exception as error:
            logger.error(f"Erreur : {error}")

            if connection:
                connection.rollback()

            return False

        finally:
            if cursor:
                cursor.close()

            if connection:
                connection.close()
                logger.info("Connexion fermée.")


if __name__ == "__main__":
    tester = DatabaseConnectionTester()
    success = tester.run()
    sys.exit(0 if success else 1)