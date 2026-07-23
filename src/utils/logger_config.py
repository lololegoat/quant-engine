"""
Module: Configuration globale et rotative du système de Logging.
Auteur: Quant-CTO-Architect
Description: Initialise des gestionnaires de flux (console) et de fichiers rotatifs
             pour s'assurer qu'aucun journal de production ne sature le disque dur.
"""

import logging
import os
from logging.handlers import RotatingFileHandler


def setup_global_logging(
    log_dir: str = "logs", log_filename: str = "quant_infra.log"
) -> logging.Logger:
    """
    Configure un système de logging robuste avec sortie double : Console (INFO+) et Fichier Rotatif (DEBUG+).
    """
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    log_path = os.path.join(log_dir, log_filename)

    # Récupération du logger racine de notre infrastructure
    logger = logging.getLogger("QuantInfra")
    logger.setLevel(logging.DEBUG)  # Niveau de capture global

    # Évite d'ajouter plusieurs handlers si la fonction est appelée plusieurs fois
    if logger.handlers:
        return logger

    # 1. Handler Console (Sortie épurée pour l'opérateur de marché)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] (%(name)s) - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)

    # 2. Handler Fichier Rotatif (Historique complet pour l'audit technique de production)
    # Limite à 5 fichiers de 10 Mo chacun
    file_handler = RotatingFileHandler(
        log_path, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(filename)s:%(lineno)d] (%(name)s) - %(message)s"
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    logger.info(f"Système de logging initialisé. Fichier de sortie : {log_path}")
    return logger
