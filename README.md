# PayOps Agent

Framework-agnostic AI agent for payment operations, KYC limit verification, and transaction dispute resolution. Built with Python, strict Pydantic tool schemas, and a raw ReAct control loop—decoupled from any single LLM vendor or cloud runtime so it can run locally today and plug into LangGraph, PydanticAI, or AWS Bedrock later.

## Architecture

```mermaid
flowchart LR
    U["User / Ops Query"] --> A["ReAct Agent Loop<br/>src/agent.py"]
    A <-->|"tool_calls / tool_results"| T["Tool Registry and Pydantic Validation<br/>src/tools.py"]
    T --> D["Deterministic Data Layer<br/>src/database.py"]
    D --> J[("db/mock_data.json")]
```

## Key Features

- **Strict Pydantic validation.** Every tool enforces runtime types, numeric bounds (`gt=0`), and enum allow-lists (`Literal[...]`) before touching the data layer.
- **Provider-neutral tool specs.** `get_tool_definitions()` emits standard JSON Schema compatible with OpenAI, Google Gemini, Anthropic, and AWS Bedrock.
- **Deterministic guardrails.** Business rules (blocking disputes on `PENDING` or `FAILED` transactions, preventing duplicate tickets, enforcing frozen-account checks) live in Python rather than in prompt text.
- **Safe error recovery.** Invalid arguments and rule violations return structured `{"ok": false, "error": "..."}` envelopes so the agent can explain failures instead of crashing or hallucinating.

## Setup and usage

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```bash
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=gemini-2.5-flash
```

`LLM_API_KEY` also accepts `OPENAI_API_KEY`. If `LLM_BASE_URL` and `LLM_MODEL` are omitted, the agent defaults to `https://api.openai.com/v1` and `gpt-4o-mini`.

Run the interactive CLI:

```bash
python3 -m src.agent
```

Run the test suite:

```bash
pytest -v
```
