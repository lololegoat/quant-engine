import logging
import os
import subprocess
from pathlib import Path

from dotenv import load_dotenv

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
)

logger = logging.getLogger(__name__)


class DatabaseRestoreManager:
    """
    Gestionnaire professionnel de restauration PostgreSQL.

    Permet de restaurer une base de données à partir
    d'un fichier dump PostgreSQL (.dump) généré par pg_dump.
    """

    def __init__(self) -> None:

        self.root_dir = Path(__file__).resolve().parents[2]
        self.env_path = self.root_dir / "config" / ".env"
        self.backup_dir = self.root_dir / "data" / "backups"

        if self.env_path.exists():
            load_dotenv(self.env_path)
            logger.info("Configuration d'environnement chargée.")
        else:
            logger.warning("Fichier .env introuvable.")

        self.host = os.getenv("DB_HOST", "127.0.0.1")
        self.port = os.getenv("DB_PORT", "5432")
        self.user = os.getenv("DB_USER", "quant_user")
        self.password = os.getenv("DB_PASSWORD", "quant_secure_pass_2026")
        self.database = os.getenv("DB_NAME", "quant_research")

    def restore_backup(self, filename: str) -> bool:
        """
        Restaure une sauvegarde PostgreSQL.

        Args:
            filename: Nom du fichier .dump présent dans data/backups/

        Returns:
            bool
        """

        backup_file = self.backup_dir / filename

        if not backup_file.exists():
            logger.error(f"Fichier introuvable : {backup_file}")
            return False

        logger.info(f"Début de la restauration : {backup_file.name}")

        env = os.environ.copy()
        env["PGPASSWORD"] = self.password

        cmd = [
            "pg_restore",
            "-h",
            self.host,
            "-p",
            self.port,
            "-U",
            self.user,
            "-d",
            self.database,
            "--clean",
            "--if-exists",
            "--verbose",
            str(backup_file),
        ]

        try:

            subprocess.run(
                cmd,
                env=env,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            logger.info("Restauration terminée avec succès.")
            return True

        except subprocess.CalledProcessError as e:

            logger.error(f"Erreur pg_restore :\n{e.stderr}")
            return False

        except FileNotFoundError:

            logger.error(
                "pg_restore est introuvable. " "Installez le client PostgreSQL."
            )
            return False

        except Exception as e:

            logger.error(f"Erreur inconnue : {e}")
            return False


if __name__ == "__main__":

    manager = DatabaseRestoreManager()

    backups = sorted(
        manager.backup_dir.glob("*.dump"), key=lambda x: x.stat().st_mtime, reverse=True
    )

    if not backups:
        logger.error("Aucune sauvegarde disponible.")
        raise SystemExit(1)

    latest_backup = backups[0]

    logger.info(f"Sauvegarde sélectionnée : {latest_backup.name}")

    manager.restore_backup(latest_backup.name)
