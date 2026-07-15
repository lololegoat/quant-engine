from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, List, Any, Optional

class BaseDataProvider(ABC):
    """
    Classe de base abstraite (Interface) définissant le contrat strict
    que tout fournisseur de données de marché doit respecter.
    """

    @abstractmethod
    def get_historical_prices(
        self, 
        ticker: str, 
        start_date: datetime, 
        end_date: datetime, 
        interval: str = "1d"
    ) -> List[Dict[str, Any]]:
        """
        Récupère l'historique des prix sous forme de liste de dictionnaires standardisés.
        Chaque dictionnaire doit contenir au minimum : 
        {"timestamp": datetime, "open": float, "high": float, "low": float, "close": float, "volume": int}

        Args:
            ticker (str): Symbole de l'actif (ex: 'AAPL').
            start_date (datetime): Date de début de l'historique.
            end_date (datetime): Date de fin de l'historique.
            interval (str): Fréquence des barres ('1d', '1h', '1m', etc.).

        Returns:
            List[Dict[str, Any]]: Historique temporel des bougies financières.
        """
        pass

    @abstractmethod
    def get_company_fundamentals(self, ticker: str) -> Dict[str, Any]:
        """
        Récupère les données fondamentales clés de l'entreprise.

        Args:
            ticker (str): Symbole de l'actif.

        Returns:
            Dict[str, Any]: Métriques fondamentales clés (PE Ratio, Market Cap, ROIC, etc.).
        """
        pass