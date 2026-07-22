import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from src.core.fundamental_parser import FundamentalParser
from src.models.financial_metrics import FinancialMetrics

@pytest.fixture
def mock_db_manager():
    db = MagicMock()
    db.fetch_query = AsyncMock()
    return db

@pytest.fixture
def sample_payload():
    return {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {"val": 1000000, "fy": 2024, "form": "10-K"}
                        ]
                    }
                }
            }
        }
    }

@pytest.mark.asyncio
async def test_load_last_filing_payload(mock_db_manager, sample_payload):
    parser = FundamentalParser(mock_db_manager)
    mock_db_manager.fetch_query.return_return_value = [{"raw_payload": sample_payload}]
    mock_db_manager.fetch_query.side_effect = lambda q, *args: asyncio.Future().set_result([{"raw_payload": sample_payload}])
    
    # Correction de l'AsyncMock pour retourner une liste de dicts
    mock_db_manager.fetch_query.return_value = [{"raw_payload": sample_payload}]
    
    result = await parser.load_last_filing_payload("AAPL")
    
    assert result == sample_payload
    mock_db_manager.fetch_query.assert_called_once()
    assert "AAPL" in mock_db_manager.fetch_query.call_args[0]

@pytest.mark.asyncio
async def test_get_normalized_fundamentals(mock_db_manager, sample_payload):
    parser = FundamentalParser(mock_db_manager)
    mock_db_manager.fetch_query.return_value = [{"raw_payload": sample_payload}]
    
    metrics = await parser.get_normalized_fundamentals("AAPL", 2024)
    
    assert isinstance(metrics, FinancialMetrics)
    assert metrics.ticker == "AAPL"
    assert metrics.year == 2024
    assert metrics.revenues == 1000000.0
