from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "db" / "mock_data.json"


def _load_db() -> dict[str, Any]:
    with DB_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _save_db(data: dict[str, Any]) -> None:
    with DB_PATH.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_account(account_id: str) -> dict[str, Any] | None:
    db = _load_db()
    account = db["accounts"].get(account_id.upper())
    if not account:
        return None
    return {"account_id": account_id.upper(), **account}


def get_transaction(transaction_id: str) -> dict[str, Any] | None:
    db = _load_db()
    txn = db["transactions"].get(transaction_id.upper())
    if not txn:
        return None
    return {"transaction_id": transaction_id.upper(), **txn}


def list_transactions(account_id: str) -> list[dict[str, Any]]:
    db = _load_db()
    target = account_id.upper()
    return [
        {"transaction_id": txn_id, **txn}
        for txn_id, txn in db["transactions"].items()
        if txn["account_id"] == target
    ]


def check_kyc_limit(account_id: str, amount: float) -> dict[str, Any]:
    account = get_account(account_id)
    if not account:
        return {"ok": False, "error": f"Account {account_id} not found."}

    if amount <= 0:
        return {"ok": False, "error": "Amount must be greater than zero."}

    remaining = round(account["daily_kyc_limit"] - account["spent_today"], 2)
    allowed = account["status"] == "ACTIVE" and amount <= remaining

    return {
        "ok": True,
        "account_id": account["account_id"],
        "status": account["status"],
        "requested_amount": amount,
        "remaining_daily_limit": remaining,
        "allowed": allowed,
    }


def create_dispute(transaction_id: str, reason_code: str) -> dict[str, Any]:
    db = _load_db()
    txn_key = transaction_id.upper()
    txn = db["transactions"].get(txn_key)

    if not txn:
        return {"ok": False, "error": f"Transaction {transaction_id} not found."}
    if txn["disputed"]:
        return {"ok": False, "error": f"Transaction {txn_key} is already disputed."}
    if txn["status"] != "SETTLED":
        return {
            "ok": False,
            "error": f"Only SETTLED transactions can be disputed (current: {txn['status']}).",
        }

    ticket_id = f"DSP-{uuid.uuid4().hex[:6].upper()}"
    dispute = {
        "ticket_id": ticket_id,
        "transaction_id": txn_key,
        "reason_code": reason_code.upper(),
        "status": "OPEN",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    txn["disputed"] = True
    txn["status"] = "DISPUTED"
    db["disputes"][ticket_id] = dispute
    _save_db(db)

    return {"ok": True, "dispute": dispute}