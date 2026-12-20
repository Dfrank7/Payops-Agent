from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import database
from src.tools import execute_tool, get_tool_definitions


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect DB_PATH to a fresh copy of mock data for each test."""
    source_db = Path(__file__).resolve().parent.parent / "db" / "mock_data.json"
    isolated_db = tmp_path / "mock_data.json"
    isolated_db.write_text(source_db.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(database, "DB_PATH", isolated_db)
    return isolated_db


def test_tool_definitions_present() -> None:
    names = {tool["name"] for tool in get_tool_definitions()}
    assert names == {
        "get_account",
        "get_transaction",
        "list_transactions",
        "check_kyc_limit",
        "create_dispute",
    }


def test_get_account_normalizes_case(temp_db: Path) -> None:
    result = execute_tool("get_account", {"account_id": "acc-1001"})
    assert result["ok"] is True
    assert result["account"]["account_id"] == "ACC-1001"
    assert result["account"]["tier"] == "TIER_3"


def test_check_kyc_limit_blocks_over_limit(temp_db: Path) -> None:
    result = execute_tool("check_kyc_limit", {"account_id": "ACC-1002", "amount": 180.0})
    assert result["ok"] is True
    assert result["remaining_daily_limit"] == 50.0
    assert result["allowed"] is False


def test_check_kyc_limit_rejects_negative_amount(temp_db: Path) -> None:
    result = execute_tool("check_kyc_limit", {"account_id": "ACC-1002", "amount": -10})
    assert result["ok"] is False
    assert result["error"] == "Invalid tool arguments."


def test_check_kyc_limit_blocks_frozen_account(temp_db: Path) -> None:
    result = execute_tool("check_kyc_limit", {"account_id": "ACC-1003", "amount": 50.0})
    assert result["ok"] is True
    assert result["status"] == "FROZEN"
    assert result["allowed"] is False


def test_create_dispute_rejects_pending_transaction(temp_db: Path) -> None:
    result = execute_tool(
        "create_dispute",
        {"transaction_id": "TXN-8823", "reason_code": "SERVICE_NOT_RECEIVED"},
    )
    assert result["ok"] is False
    assert "PENDING" in result["error"]


def test_create_dispute_rejects_invalid_reason_code(temp_db: Path) -> None:
    result = execute_tool(
        "create_dispute",
        {"transaction_id": "TXN-8821", "reason_code": "UNKNOWN_REASON"},
    )
    assert result["ok"] is False
    assert result["error"] == "Invalid tool arguments."


def test_create_dispute_succeeds_and_prevents_duplicates(temp_db: Path) -> None:
    first = execute_tool(
        "create_dispute",
        {"transaction_id": "TXN-8821", "reason_code": "UNAUTHORIZED"},
    )
    assert first["ok"] is True
    assert first["dispute"]["ticket_id"].startswith("DSP-")

    second = execute_tool(
        "create_dispute",
        {"transaction_id": "TXN-8821", "reason_code": "UNAUTHORIZED"},
    )
    assert second["ok"] is False
    assert "already disputed" in second["error"]

    saved = json.loads(temp_db.read_text(encoding="utf-8"))
    assert saved["transactions"]["TXN-8821"]["status"] == "DISPUTED"


def test_unknown_tool_returns_error(temp_db: Path) -> None:
    result = execute_tool("drop_tables", {})
    assert result["ok"] is False
    assert "Unknown tool" in result["error"]