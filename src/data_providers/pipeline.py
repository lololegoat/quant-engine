import logging
from datetime import datetime
from typing import List, Dict, Any
from src.data_providers.interfaces import BaseDataProvider

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s'
)
logger = logging.getLogger(__name__)


class DataIngestionPipeline:
    """
    Pipeline métier chargé d'exécuter la récupération et la validation des données.
    Ce composant applique strictement l'injection de dépendances (Dependency Injection) :
    il ne sait pas *comment* les données sont récupérées, il sait seulement que le fournisseur
    reçu respecte l'interface 'BaseDataProvider'.
    """

    def __init__(self, data_provider: BaseDataProvider) -> None:
        """
        Injecte l'implémentation concrète du fournisseur de données.
        
        Args:
            data_provider (BaseDataProvider): Instance d'un fournisseur héritant de BaseDataProvider.
        """
        self.provider: BaseDataProvider = data_provider

    def run_ingestion_test(self, ticker: str) -> Dict[str, Any]:
        """
        Simule l'exécution complète d'un cycle d'ingestion pour validation.
        """
        logger.info(f"Démarrage de l'ingestion pour l'actif : {ticker}")
        
        # 1. Données fondamentales
        fundamentals = self.provider.get_company_fundamentals(ticker)
        logger.info(
            f"Fondamentaux récupérés pour {ticker} | "
            f"Market Cap: {fundamentals['market_cap']:,} $ | "
            f"P/E Ratio: {fundamentals['pe_ratio']} | "
            f"ROIC: {fundamentals['roic'] * 100:.2f}%"
        )

        # 2. Données de prix (sur une fenêtre de 5 jours ouvrés)
        start_date = datetime(2026, 7, 1)
        end_date = datetime(2026, 7, 8)
        
        prices = self.provider.get_historical_prices(ticker, start_date, end_date)
        logger.info(f"Nombre de bougies de prix récupérées : {len(prices)}")
        
        for price in prices:
            logger.info(
                f"Date: {price['timestamp'].strftime('%Y-%m-%d')} | "
                f"Open: {price['open']} | "
                f"Close: {price['close']} | "
                f"Volume: {price['volume']:,}"
            )

        return {
            "ticker": ticker,
            "fundamentals": fundamentals,
            "prices_count": len(prices)
        }


if __name__ == "__main__":
    from src.data_providers.mock_provider import MockDataProvider

    logger.info("Initialisation du fournisseur factice (Mock)...")
    mock_provider = MockDataProvider()

    logger.info("Injection du fournisseur dans le pipeline de données...")
    pipeline = DataIngestionPipeline(data_provider=mock_provider)

    # Exécution du test d'ingestion
    result = pipeline.run_ingestion_test("AAPL")
    logger.info("Validation du test d'ingestion terminée avec succès.")