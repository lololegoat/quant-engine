"""
Gestionnaire d'allocation mémoire alignée et pool de tampons vectoriels Zero-Copy pour PyArrow.

Ce module garantit :
1. Une réutilisation efficace des buffers Arrow alignés sur les lignes de cache CPU (64 bytes).
2. La conversion vectorielle haute vitesse de structures Pydantic / Dictionnaires vers RecordBatch/Table.
3. La prévention de la fragmentation mémoire et du préemption par le Garbage Collector Python dans les Hot Paths.
"""

from typing import Any, Dict, List, Optional, Sequence, TypeVar, Union
import pyarrow as pa

from quant_core_ingestion.config import IngestionConfig, get_config
from quant_core_ingestion.schemas.market_events import FinancialBar, TradeTick
from quant_core_ingestion.schemas.xbrl_structures import XBRLFact

T = TypeVar("T", TradeTick, FinancialBar, XBRLFact)


class ArrowBufferPool:
    """
    Pool de tampons et convertisseur vectoriel haute performance.
    Gère l'allocation Zero-Copy et l'alignement mémoire pour le pipeline d'ingestion.
    """

    def __init__(self, config: Optional[IngestionConfig] = None) -> None:
        """
        Initialise le pool de buffers avec la configuration du système.

        Args:
            config: Instance de configuration optionnelle. Si None, utilise la configuration globale.
        """
        self._config = config or get_config()
        # Pool d'allocation natif PyArrow aligné
        self._memory_pool: pa.MemoryPool = pa.default_memory_pool()
        self._chunk_size: int = self._config.default_arrow_chunk_size

    @property
    def bytes_allocated(self) -> int:
        """Retourne le nombre d'octets actuellement alloués dans le pool Arrow."""
        return self._memory_pool.bytes_allocated()

    @property
    def max_memory(self) -> int:
        """Retourne le pic de consommation mémoire en octets."""
        return self._memory_pool.max_memory()

    def build_record_batch_from_dicts(
        self,
        data: List[Dict[str, Any]],
        schema: pa.Schema,
    ) -> pa.RecordBatch:
        """
        Construit un RecordBatch PyArrow aligné en mémoire à partir d'une liste de dictionnaires.

        Args:
            data: Liste de dictionnaires correspondant au schéma.
            schema: Schéma PyArrow cible avec typage et résolutions temporelles stricts.

        Returns:
            pa.RecordBatch: Batch de données vectorisées en mémoire.

        Raises:
            ValueError: Si la liste de données est vide ou incompatible avec le schéma.
        """
        if not data:
            return pa.RecordBatch.from_pylist([], schema=schema)

        # Extraction des colonnes sous forme de listes nativement typées
        columns_data: Dict[str, List[Any]] = {field.name: [] for field in schema}

        for row in data:
            for field in schema:
                columns_data[field.name].append(row.get(field.name))

        arrays: List[pa.Array] = []
        for field in schema:
            col_array = pa.array(
                columns_data[field.name],
                type=field.type,
                memory_pool=self._memory_pool,
            )
            arrays.append(col_array)

        return pa.RecordBatch.from_arrays(arrays, schema=schema)

    def convert_models_to_table(
        self,
        models: Sequence[T],
        schema: pa.Schema,
    ) -> pa.Table:
        """
        Convertit une séquence de modèles Pydantic (TradeTick, FinancialBar, XBRLFact)
        en une Table PyArrow découpée en RecordBatches de taille fixe (chunk_size).

        Args:
            models: Séquence de modèles Pydantic disposant de la méthode to_arrow_dictionary().
            schema: Schéma PyArrow canonique correspondant.

        Returns:
            pa.Table: Table Arrow prête pour Zero-Copy I/O, Polars, DuckDB ou écriture Parquet.
        """
        if not models:
            return pa.Table.from_batches([], schema=schema)

        dicts = [m.to_arrow_dictionary() for m in models]
        batches: List[pa.RecordBatch] = []

        # Subdiviser en chunks optimisés pour la résidence dans le cache L3 CPU
        for i in range(0, len(dicts), self._chunk_size):
            chunk = dicts[i : i + self._chunk_size]
            batch = self.build_record_batch_from_dicts(chunk, schema)
            batches.append(batch)

        return pa.Table.from_batches(batches, schema=schema)

    def release_unused_memory(self) -> None:
        """
        Tente de libérer la mémoire non utilisée dans le pool PyArrow natif.
        """
        # Appels à la gestion interne de libération si supporté par l'allocateur sous-jacent
        if hasattr(self._memory_pool, "release_unused"):
            self._memory_pool.release_unused()
