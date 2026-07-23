import logging
import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

# Configuration du système de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
)
logger = logging.getLogger(__name__)


class DatabaseConnector:
    """
    Gère la connexion et l'initialisation de la base de données PostgreSQL
    pour notre infrastructure quantitative.
    """

    def __init__(self) -> None:
        # Recherche du fichier .env dans le répertoire config
        env_path = Path(__file__).resolve().parents[2] / "config" / ".env"
        if env_path.exists():
            load_dotenv(dotenv_path=env_path)
            logger.info(
                f"Fichier d'environnement chargé avec succès depuis : {env_path}"
            )
        else:
            logger.warning(
                "Aucun fichier .env trouvé dans config/. Utilisation des variables système."
            )

        self.host: str = os.getenv("DB_HOST", "127.0.0.1")
        self.port: str = os.getenv("DB_PORT", "5432")
        self.user: str = os.getenv("DB_USER", "quant_user")
        self.password: str = os.getenv("DB_PASSWORD", "quant_secure_pass_2026")
        self.database: str = os.getenv("DB_NAME", "quant_research")

    def test_connection(self) -> bool:
        """
        Tente de se connecter à la base de données et exécute une requête de base.

        Returns:
            bool: True si la connexion et le test réussissent, False sinon.
        """
        connection = None
        try:
            logger.info(
                f"Tentative de connexion à postgres_quant ({self.host}:{self.port}/{self.database})..."
            )

            connection = psycopg2.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                connect_timeout=5,
            )

            cursor = connection.cursor()
            cursor.execute("SELECT version();")
            db_version = cursor.fetchone()

            logger.info("Connexion établie avec succès avec PostgreSQL !")
            logger.info(
                f"Version de la base de données : {db_version[0] if db_version else 'Inconnue'}"
            )

            cursor.close()
            return True

        except psycopg2.OperationalError as op_err:
            logger.error(
                f"Échec de connexion opérationnelle. "
                f"Assurez-vous que le conteneur Docker est bien démarré : {op_err}"
            )
            return False
        except Exception as e:
            logger.error(
                f"Une erreur inattendue est survenue lors de la connexion : {e}"
            )
            return False
        finally:
            if connection is not None:
                connection.close()
                logger.info("Connexion fermée proprement.")


if __name__ == "__main__":
    connector = DatabaseConnector()
    success = connector.test_connection()
    if success:
        logger.info("Validation de l'infrastructure de stockage : OK.")
    else:
        logger.error("Validation de l'infrastructure de stockage : ÉCHEC.")
