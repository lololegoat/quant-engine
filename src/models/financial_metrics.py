"""
Module: Modèle de données unifié pour les métriques financières.
Auteur: Quant-CTO-Architect
Description: Définit le Data Transfer Object (DTO) 'FinancialMetrics' assurant 
             le transport des variables fondamentales normalisées XBRL.
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, Any

@dataclass(frozen=True)
class FinancialMetrics:
    """
    Conteneur de données immuable regroupant l'ensemble des métriques comptables 
    et financières normalisées nécessaires aux moteurs de screening du fonds.
    """
    ticker: str
    year: int

    # --- COMPTE DE RÉSULTAT (INCOME STATEMENT) ---
    revenues: float = 0.0
    cost_of_goods_sold: float = 0.0
    gross_profit: float = 0.0
    operating_income: float = 0.0  # EBIT
    net_income: float = 0.0
    depreciation_and_amortization: float = 0.0

    # --- BILAN - ACTIF (BALANCE SHEET - ASSETS) ---
    current_assets: float = 0.0
    cash_and_equivalents: float = 0.0
    receivables: float = 0.0
    inventory: float = 0.0
    total_assets: float = 0.0
    property_plant_equipment_net: float = 0.0

    # --- BILAN - PASSIF & CAPITAUX PROPRES (BALANCE SHEET - LIABILITIES & EQUITY) ---
    current_liabilities: float = 0.0
    short_term_debt: float = 0.0
    long_term_debt: float = 0.0
    total_liabilities: float = 0.0
    retained_earnings: float = 0.0
    total_shareholders_equity: float = 0.0

    # --- FLUX DE TRÉSORERIE (CASH FLOW STATEMENT) ---
    operating_cash_flow: float = 0.0
    capital_expenditures: float = 0.0

    # --- MÉDONNÉES DU FILING ---
    shares_outstanding_xbrl: float = 0.0
    additional_data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """
        Convertit l'instance en dictionnaire standard (utile pour la sérialisation).
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FinancialMetrics":
        """
        Instancie l'objet à partir d'un dictionnaire brut en filtrant les clés superflues.
        """
        # Filtrer uniquement les clés valides de la dataclass pour éviter les TypeError
        valid_keys = cls.__dataclass_fields__.keys()
        filtered_data = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered_data)


if __name__ == "__main__":
    # Test d'intégration unitaire et validation des contraintes structurelles
    print("[MODEL] Validation de la structure FinancialMetrics V2...")
    
    mock_payload = {
        "ticker": "AAPL",
        "year": 2024,
        "operating_income": 119_437_000_000.0,
        "total_assets": 365_000_000_000.0,
        "clés_inconnue_sec_edgar": "donnée_parasite"
    }
    
    metrics = FinancialMetrics.from_dict(mock_payload)
    
    print("\n=======================================================")
    print("        VÉRIFICATION STRUCTURE MODELE V2")
    print("=======================================================")
    print(f" Ticker Extrait       : {metrics.ticker}")
    print(f" Année Fiscale        : {metrics.year}")
    print(f" EBIT (Operating Inc) : {metrics.operating_income:,.2f} $")
    print(f" Total Assets         : {metrics.total_assets:,.2f} $")
    print(f" Cash (Défaut)        : {metrics.cash_and_equivalents:,.2f} $")
    print("=======================================================\n")