from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from src.database import (
    check_kyc_limit,
    create_dispute,
    get_account,
    get_transaction,
    list_transactions,
)


# ---------------------------------------------------------------------------
# 1. Pydantic Input Schemas (what the LLM is allowed to pass)
# ---------------------------------------------------------------------------

class GetAccountInput(BaseModel):
    account_id: str = Field(
        ...,
        min_length=3,
        description="The customer account identifier, e.g. 'ACC-1001'.",
    )


class GetTransactionInput(BaseModel):
    transaction_id: str = Field(
        ...,
        min_length=3,
        description="The transaction identifier, e.g. 'TXN-8821'.",
    )


class ListTransactionsInput(BaseModel):
    account_id: str = Field(
        ...,
        min_length=3,
        description="The account ID whose transactions should be listed, e.g. 'ACC-1001'.",
    )


class CheckKycLimitInput(BaseModel):
    account_id: str = Field(
        ...,
        min_length=3,
        description="The customer account identifier, e.g. 'ACC-1002'.",
    )
    amount: float = Field(
        ...,
        gt=0,
        description="The proposed transaction amount in USD. Must be greater than 0.",
    )


class CreateDisputeInput(BaseModel):
    transaction_id: str = Field(
        ...,
        min_length=3,
        description="The ID of the SETTLED transaction to dispute, e.g. 'TXN-8821'.",
    )
    reason_code: Literal[
        "UNAUTHORIZED",
        "DUPLICATE_CHARGE",
        "SERVICE_NOT_RECEIVED",
        "INCORRECT_AMOUNT",
    ] = Field(
        ...,
        description="Standardized dispute reason code.",
    )


# ---------------------------------------------------------------------------
# 2. Tool Handlers (consistent {ok, ...} envelope for the LLM)
# ---------------------------------------------------------------------------

def _handle_get_account(args: GetAccountInput) -> dict[str, Any]:
    account = get_account(args.account_id)
    if not account:
        return {"ok": False, "error": f"Account '{args.account_id}' not found."}
    return {"ok": True, "account": account}


def _handle_get_transaction(args: GetTransactionInput) -> dict[str, Any]:
    txn = get_transaction(args.transaction_id)
    if not txn:
        return {"ok": False, "error": f"Transaction '{args.transaction_id}' not found."}
    return {"ok": True, "transaction": txn}


def _handle_list_transactions(args: ListTransactionsInput) -> dict[str, Any]:
    txns = list_transactions(args.account_id)
    return {"ok": True, "account_id": args.account_id.upper(), "transactions": txns}


def _handle_check_kyc_limit(args: CheckKycLimitInput) -> dict[str, Any]:
    return check_kyc_limit(args.account_id, args.amount)


def _handle_create_dispute(args: CreateDisputeInput) -> dict[str, Any]:
    return create_dispute(args.transaction_id, args.reason_code)


# ---------------------------------------------------------------------------
# 3. Registry & Dispatcher (framework-agnostic)
# ---------------------------------------------------------------------------

ToolEntry = dict[str, Any]

TOOL_REGISTRY: dict[str, ToolEntry] = {
    "get_account": {
        "description": "Retrieve account details including balance, KYC tier, daily limit, and status.",
        "schema": GetAccountInput,
        "handler": _handle_get_account,
    },
    "get_transaction": {
        "description": "Look up a single transaction by ID to inspect its amount, merchant, status, and failure reason.",
        "schema": GetTransactionInput,
        "handler": _handle_get_transaction,
    },
    "list_transactions": {
        "description": "List all transactions associated with a specific customer account ID.",
        "schema": ListTransactionsInput,
        "handler": _handle_list_transactions,
    },
    "check_kyc_limit": {
        "description": "Check whether an account is active and has enough remaining daily KYC limit for an amount.",
        "schema": CheckKycLimitInput,
        "handler": _handle_check_kyc_limit,
    },
    "create_dispute": {
        "description": "Open a formal dispute ticket for a SETTLED transaction that is not already disputed.",
        "schema": CreateDisputeInput,
        "handler": _handle_create_dispute,
    },
}


def get_tool_definitions() -> list[dict[str, Any]]:
    """Return provider-neutral tool specs (name, description, JSON Schema)."""
    return [
        {
            "name": name,
            "description": entry["description"],
            "input_schema": entry["schema"].model_json_schema(),
        }
        for name, entry in TOOL_REGISTRY.items()
    ]


def execute_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Validate arguments against the tool's Pydantic schema and run the handler."""
    entry = TOOL_REGISTRY.get(name)
    if not entry:
        return {"ok": False, "error": f"Unknown tool: '{name}'."}

    schema: type[BaseModel] = entry["schema"]
    handler: Callable[[BaseModel], dict[str, Any]] = entry["handler"]

    try:
        validated = schema.model_validate(arguments)
    except ValidationError as exc:
        return {
            "ok": False,
            "error": "Invalid tool arguments.",
            "details": exc.errors(include_url=False),
        }

    return handler(validated) 