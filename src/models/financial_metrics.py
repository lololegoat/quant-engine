"""
FinancialMetrics V3
===================

DTO immuable regroupant toutes les métriques fondamentales utilisées
par les moteurs quantitatifs.

Tous les calculateurs (ROIC, Piotroski, Altman, Beneish, DCF, etc.)
ne manipulent QUE cette classe.

Auteur : ChatGPT Quant Engine V3
"""

from dataclasses import dataclass, field, fields, asdict
from typing import Dict, Any


@dataclass(frozen=True, slots=True)
class FinancialMetrics:

    ####################################################
    # Identification
    ####################################################

    ticker: str
    year: int

    ####################################################
    # Income Statement
    ####################################################

    revenues: float = 0.0

    cost_of_goods_sold: float = 0.0

    gross_profit: float = 0.0

    operating_income: float = 0.0      # EBIT

    net_income: float = 0.0

    depreciation_and_amortization: float = 0.0

    interest_expense: float = 0.0

    income_tax_expense: float = 0.0

    ####################################################
    # Balance Sheet
    ####################################################

    current_assets: float = 0.0

    cash_and_equivalents: float = 0.0

    receivables: float = 0.0

    inventory: float = 0.0

    total_assets: float = 0.0

    property_plant_equipment_net: float = 0.0

    current_liabilities: float = 0.0

    short_term_debt: float = 0.0

    long_term_debt: float = 0.0

    total_liabilities: float = 0.0

    retained_earnings: float = 0.0

    total_shareholders_equity: float = 0.0

    ####################################################
    # Cash Flow
    ####################################################

    operating_cash_flow: float = 0.0

    capital_expenditures: float = 0.0

    ####################################################
    # Market
    ####################################################

    shares_outstanding: float = 0.0

    ####################################################
    # Extra
    ####################################################

    additional_data: Dict[str, Any] = field(default_factory=dict)

    ####################################################
    # Helpers
    ####################################################

    @property
    def invested_capital(self) -> float:
        """
        Invested Capital institutionnel.
        """

        return max(
            self.total_assets
            - self.current_liabilities
            - self.cash_and_equivalents,
            1.0
        )

    @property
    def working_capital(self) -> float:
        return self.current_assets - self.current_liabilities

    @property
    def ebit(self) -> float:
        return self.operating_income

    @property
    def equity(self) -> float:
        return self.total_shareholders_equity

    @property
    def total_debt(self) -> float:
        return self.short_term_debt + self.long_term_debt

    ####################################################
    # Serialization
    ####################################################

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]):

        aliases = {

            "shares_outstanding_xbrl": "shares_outstanding",

            "capital_expenditures_xbrl": "capital_expenditures",

            "capex": "capital_expenditures",

        }

        cleaned = {}

        valid = {f.name for f in fields(cls)}

        for key, value in raw.items():

            key = aliases.get(key, key)

            if key in valid:

                cleaned[key] = value

        return cls(**cleaned)