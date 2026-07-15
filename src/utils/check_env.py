"""
Module : Vérification de l'environnement Python.

Description :
    Vérifie que les dépendances définies dans requirements.txt sont
    installées avec les bonnes versions.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

try:
    from importlib.metadata import version, PackageNotFoundError
except ImportError:
    from importlib_metadata import version, PackageNotFoundError


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)


def load_requirements(requirements_file: Path) -> dict[str, str]:
    """
    Charge les dépendances depuis requirements.txt.

    Args:
        requirements_file: Chemin vers requirements.txt.

    Returns:
        Dictionnaire {package: version}.
    """
    packages = {}

    if not requirements_file.exists():
        raise FileNotFoundError(
            f"Impossible de trouver {requirements_file}"
        )

    with requirements_file.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()

            if not line or line.startswith("#"):
                continue

            if "==" in line:
                package, package_version = line.split("==", 1)
                packages[package.strip()] = package_version.strip()

    return packages


def verify_environment() -> bool:
    """
    Vérifie que les versions installées correspondent à requirements.txt.
    """
    root = Path(__file__).resolve().parents[2]
    requirements = load_requirements(root / "requirements.txt")

    logger.info("Vérification de l'environnement Python...")

    errors = False

    for package, required_version in requirements.items():

        try:
            installed_version = version(package)

            if installed_version == required_version:
                logger.info(
                    f"OK  {package} ({installed_version})"
                )
            else:
                logger.warning(
                    f"{package} : attendu {required_version} | installé {installed_version}"
                )
                errors = True

        except PackageNotFoundError:
            logger.error(f"{package} n'est pas installé.")
            errors = True

    if errors:
        logger.error("Environnement NON conforme.")
        return False

    logger.info("Toutes les dépendances sont conformes.")
    return True


if __name__ == "__main__":
    success = verify_environment()
    sys.exit(0 if success else 1)
