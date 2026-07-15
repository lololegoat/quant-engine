import os
from pathlib import Path
import logging

# Configuration du logging minimaliste
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def setup_project_structure():
    """
    Crée l'arborescence normalisée d'un hedge fund quantitatif.
    """
    base_path = Path.cwd()
    
    structure = [
        "src/data_ingestion",      # Pipeline SEC/Yahoo
        "src/database",            # Scripts SQL/Postgres
        "src/analysis",            # Modèles (Beneish, etc)
        "src/execution",           # Connecteurs API Brokers
        "src/utils",               # Logging, config
        "tests",                   # Tests unitaires
        "data/raw",                # Données sources (non versionnées)
        "data/processed",          # Données nettoyées
        "logs",                    # Journaux d'exécution
        "config"                   # Fichiers .env, yaml
    ]

    try:
        for folder in structure:
            path = base_path / folder
            path.mkdir(parents=True, exist_ok=True)
            # Création d'un __init__.py pour les modules python
            if "src" in folder:
                (path / "__init__.py").touch()
        
        # Création du .gitignore
        with open(base_path / ".gitignore", "w") as f:
            f.write("venv/\n__pycache__/\n*.pyc\nlogs/*.log\ndata/\n.env\n.vscode/")
            
        logging.info("Architecture créée avec succès.")
        
    except Exception as e:
        logging.error(f"Erreur lors de la création : {e}")

if __name__ == "__main__":
    setup_project_structure()