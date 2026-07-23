"""
Définitions des structures Pydantic V2 et des schémas PyArrow pour les faits et métadonnées XBRL.

Permet de représenter :
1. Les contextes temporels (Instant vs Duration) et dimensionnels (Axes/Segments) de la SEC.
2. Les unités de mesure monétaires et non monétaires.
3. Les faits comptables isolés (XBRLFact) et leur instance globale (XBRLInstance).
4. La sérialisation vectorielle Zero-Copy via PyArrow Table pour intégration dans les moteurs analytiques.
"""

from typing import Any, Dict, List, Optional
import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field, field_validator

# -----------------------------------------------------------------------------
# STRUCTURES DE CONTEXTE ET D'UNITÉ XBRL
# -----------------------------------------------------------------------------


class XBRLContext(BaseModel):
    """
    Représente le contexte structurel et temporel d'un fait XBRL (<xbrli:context>).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    context_id: str = Field(
        ...,
        min_length=1,
        description="Identifiant unique du contexte dans l'instance (ex: 'FD2023Q4YTD').",
    )
    entity_cik: str = Field(
        ...,
        min_length=10,
        max_length=10,
        description="Central Index Key (CIK) SEC sur 10 chiffres complétés par des zéros à gauche.",
    )
    period_start: Optional[str] = Field(
        None,
        description="Date de début au format YYYY-MM-DD (présent pour les contextes de type 'duration').",
    )
    period_end: str = Field(
        ...,
        description="Date de fin ou date instantanée au format YYYY-MM-DD.",
    )
    is_instant: bool = Field(
        ...,
        description="True s'il s'agit d'une mesure ponctuelle (Bilan), False si durée (Compte de résultat/Flux).",
    )
    dimensions: Dict[str, str] = Field(
        default_factory=dict,
        description="Axes et membres explicites/typer (<xbrldi:explicitMember>) définissant la segment.ation.",
    )

    @field_validator("entity_cik")
    @classmethod
    def pad_cik(cls, value: str) -> str:
        """S'assure du formatage strict CIK SEC sur 10 caractères."""
        clean_cik = value.strip()
        return clean_cik.zfill(10)


class XBRLUnit(BaseModel):
    """
    Représente l'unité de mesure associée à un fait numérique (<xbrli:unit>).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit_id: str = Field(
        ...,
        min_length=1,
        description="Identifiant unique de l'unité (ex: 'usd', 'shares').",
    )
    measure: str = Field(
        ...,
        min_length=1,
        description="Mesure canonique (ex: 'iso4217:USD', 'xbrli:shares').",
    )


# -----------------------------------------------------------------------------
# FAITS ET INSTANCES XBRL
# -----------------------------------------------------------------------------


class XBRLFact(BaseModel):
    """
    Représente un fait comptable unitaire extrait d'une déclaration SEC EDGAR.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    concept: str = Field(
        ...,
        min_length=1,
        description="Nom local du concept dans la taxonomie (ex: 'Revenues', 'Assets', 'OperatingIncomeLoss').",
    )
    value: str = Field(
        ...,
        description="Valeur brute sous forme de chaîne de caractères extraite du XML.",
    )
    numeric_value: Optional[float] = Field(
        None,
        description="Valeur numérique convertie en flottant 64-bit si applicable.",
    )
    decimals: Optional[int] = Field(
        None,
        description="Précision déclarée dans le nœud XML (ex: -6 pour des millions).",
    )
    context_ref: str = Field(
        ...,
        min_length=1,
        description="Référence vers le contexte associé (XBRLContext.context_id).",
    )
    unit_ref: Optional[str] = Field(
        None,
        description="Référence vers l'unité de mesure associée (XBRLUnit.unit_id).",
    )

    @staticmethod
    def get_arrow_schema() -> pa.Schema:
        """
        Retourne le schéma PyArrow pour la vectorisation des faits comptables.
        """
        return pa.schema(
            [
                ("concept", pa.string()),
                ("value", pa.string()),
                ("numeric_value", pa.float64()),
                ("decimals", pa.int32()),
                ("context_ref", pa.string()),
                ("unit_ref", pa.string()),
            ]
        )

    def to_arrow_dictionary(self) -> Dict[str, Any]:
        """Convertit l'instance en un dictionnaire directement consommable par PyArrow Table."""
        return {
            "concept": self.concept,
            "value": self.value,
            "numeric_value": self.numeric_value,
            "decimals": self.decimals,
            "context_ref": self.context_ref,
            "unit_ref": self.unit_ref,
        }


class XBRLInstance(BaseModel):
    """
    Représentation complète d'un document XBRL analysé (Conteneur d'instance).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    cik: str = Field(
        ..., min_length=10, max_length=10, description="CIK de l'entité déclarante."
    )
    taxonomy: str = Field(
        ..., description="Taxonomie principale utilisée (ex: 'us-gaap', 'ifrs-full')."
    )
    contexts: Dict[str, XBRLContext] = Field(
        ..., description="Mappage des identifiants vers leurs contextes."
    )
    units: Dict[str, XBRLUnit] = Field(
        ..., description="Mappage des identifiants vers leurs unités."
    )
    facts: List[XBRLFact] = Field(
        ..., description="Liste exhaustive des faits comptables extraits."
    )

    @field_validator("cik")
    @classmethod
    def pad_cik(cls, value: str) -> str:
        return value.strip().zfill(10)
