import logging
import os
import subprocess
import time
from pathlib import Path

from dotenv import load_dotenv

# Configuration du système de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
)
logger = logging.getLogger(__name__)


class DatabaseBackupManager:
    """
    Gestionnaire professionnel de sauvegardes pour PostgreSQL.
    Gère l'export de dumps PostgreSQL ainsi que la politique de rétention (rotation des fichiers).
    """

    def __init__(self, retention_limit: int = 5) -> None:
        """
        Initialise le gestionnaire de sauvegarde.

        Args:
            retention_limit (int): Nombre maximal de fichiers de sauvegarde à conserver.
        """
        self.retention_limit: int = retention_limit

        # Résolution des chemins du projet
        self.root_dir: Path = Path(__file__).resolve().parents[2]
        self.env_path: Path = self.root_dir / "config" / ".env"
        self.backup_dir: Path = self.root_dir / "data" / "backups"

        # Création du dossier de destination si inexistant
        self.backup_dir.mkdir(parents=True, exist_ok=True)

        # Chargement des variables d'environnement
        if self.env_path.exists():
            load_dotenv(dotenv_path=self.env_path)
            logger.info("Configuration d'environnement chargée pour le backup.")
        else:
            logger.warning("Fichier de configuration .env introuvable dans config/")

        # Extraction des paramètres de connexion
        self.host: str = os.getenv("DB_HOST", "127.0.0.1")
        self.port: str = os.getenv("DB_PORT", "5432")
        self.user: str = os.getenv("DB_USER", "quant_user")
        self.password: str = os.getenv("DB_PASSWORD", "quant_secure_pass_2026")
        self.database: str = os.getenv("DB_NAME", "quant_research")

    def execute_backup(self) -> bool:
        """
        Exécute un dump PostgreSQL au format personnalisé (.dump).

        Returns:
            bool: True si la sauvegarde a réussi, False sinon.
        """
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        backup_filename = f"backup_{self.database}_{timestamp}.dump"
        output_filepath = self.backup_dir / backup_filename

        logger.info(
            f"Démarrage de la sauvegarde de '{self.database}' vers {output_filepath}..."
        )

        # Configuration de l'environnement pour pg_dump
        env = os.environ.copy()
        env["PGPASSWORD"] = self.password

        # Commande pg_dump au format personnalisé PostgreSQL
        cmd = [
            "pg_dump",
            "-h",
            self.host,
            "-p",
            self.port,
            "-U",
            self.user,
            "-F",
            "c",
            "-f",
            str(output_filepath),
            self.database,
        ]

        try:
            subprocess.run(
                cmd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True,
            )

            if output_filepath.exists() and output_filepath.stat().st_size > 0:
                size_mb = output_filepath.stat().st_size / (1024 * 1024)
                logger.info(
                    f"Sauvegarde réussie avec succès ! "
                    f"Fichier : {backup_filename} ({size_mb:.4f} MB)"
                )

                self._apply_retention_policy()
                return True
            else:
                logger.error("Le fichier de sauvegarde a été créé mais est vide.")
                return False

        except subprocess.CalledProcessError as e:
            logger.error(f"Erreur d'exécution de pg_dump : {e.stderr.strip()}")
            return False

        except FileNotFoundError:
            logger.error(
                "L'utilitaire 'pg_dump' est introuvable sur le système hôte. "
                "Exécutez 'sudo apt install postgresql-client' pour l'installer."
            )
            return False

        except Exception as e:
            logger.error(f"Erreur inconnue lors du backup : {e}")
            return False

    def _apply_retention_policy(self) -> None:
        """
        Analyse les fichiers présents dans le répertoire des sauvegardes et ne conserve
        que les N fichiers les plus récents basés sur leur date de modification.
        """
        logger.info("Application de la politique de rotation des sauvegardes...")

        backups: list[Path] = sorted(
            list(self.backup_dir.glob(f"backup_{self.database}_*.dump")),
            key=lambda x: x.stat().st_mtime,
        )

        if len(backups) > self.retention_limit:
            files_to_delete = backups[: -self.retention_limit]

            for file_path in files_to_delete:
                try:
                    file_path.unlink()
                    logger.info(
                        f"Ancien fichier de sauvegarde supprimé par rotation : {file_path.name}"
                    )
                except Exception as e:
                    logger.error(
                        f"Impossible de supprimer le fichier {file_path.name} : {e}"
                    )
        else:
            logger.info(
                f"Nombre de sauvegardes actuelles ({len(backups)}) inférieur ou égal "
                f"à la limite de rétention ({self.retention_limit}). "
                f"Aucune purge requise."
            )


if __name__ == "__main__":
    # Test avec une limite stricte de 3 fichiers de rétention
    manager = DatabaseBackupManager(retention_limit=3)

    logger.info("--- TEST 1 : Première sauvegarde ---")
    manager.execute_backup()

    # Garantit un timestamp différent entre les deux fichiers
    time.sleep(1)

    logger.info("--- TEST 2 : Deuxième sauvegarde pour observer l'empilement ---")
    manager.execute_backup()
