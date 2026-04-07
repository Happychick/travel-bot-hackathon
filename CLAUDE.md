# CLAUDE.md

## Project Overview

WhatsApp travel concierge agent ("Andrew") for group trip planning. Built for the Auth0 "Authorized to Act" hackathon with Token Vault securing third-party API access.

Stack: Python 3.12, FastAPI, Claude tool_use, DuckDB, Twilio, Auth0 Token Vault, Wise, Google APIs.

## Commands

```bash
# Install dependencies
uv sync

# Run server locally
uv run uvicorn andrew_bot.main:app --port 8000 --reload

# Run tests
uv run pytest tests/ -v

# Run a single test
uv run pytest tests/test_agent.py::test_run_agent_returns_text -v

# Lint
uv run ruff check src/ tests/
uv run ruff format --check src/ tests/
```

## Architecture

```
main.py (FastAPI)
  ├─ /health — liveness check
  ├─ /whatsapp/webhook — Twilio inbound → store → background agent processing
  ├─ /auth/* — Auth0 Token Vault admin setup (connect Google, Wise)
  ├─ config.py — pydantic-settings from .env
  ├─ storage/
  │   ├─ database.py — DuckDB init from schema.yml
  │   ├─ models.py — dataclasses for DB rows
  │   └─ queries.py — CRUD operations
  ├─ whatsapp/
  │   ├─ webhook.py — parse + validate Twilio → agent → send response
  │   └─ sender.py — outbound messages (1600-char chunking)
  ├─ auth/
  │   ├─ token_vault.py — unified get_credentials() for all providers
  │   └─ routes.py — /auth/status, /auth/setup, /auth/admin/refresh-token
  ├─ agent/
  │   ├─ core.py — Claude tool_use agentic loop (max 10 turns)
  │   └─ personality.md — "Talk like Andrew" system prompt
  └─ tools/
      ├─ executor.py — dispatches tool calls to implementations
      ├─ preferences.py — Google Sheets via Token Vault
      ├─ banking.py — Wise balance/payments
      ├─ accommodation.py — Airbnb MCP (stub, wire in Phase 4)
      ├─ activities.py — Tavily web search
      └─ voting.py — poll creation and tallying
```

## Key Patterns

- **Token Vault:** `auth/token_vault.py` is the single credential gateway. Google and Wise go through Token Vault (OAuth). Twilio uses .env (API key, not OAuth). Agent code calls `get_credentials(provider)` — never touches raw tokens.
- **Agent loop:** `agent/core.py` runs Claude with tool_use. Up to 10 turns. Tool calls dispatched via `tools/executor.py`. Response sent back via WhatsApp.
- **Background processing:** Webhook stores message, returns 200 immediately, then processes via agent in FastAPI BackgroundTasks (Twilio 15s timeout).
- **DuckDB schema:** `schema.yml` is the single source of truth for all table definitions.
- **Config:** All env vars via `config.py` (pydantic-settings). Never import `os.environ` directly.

## Database

DuckDB at `data/andrew_bot.db`. Schema in `schema.yml`. Tables: raw_messages, conversations, participants, survey_responses, trip_options, votes, budget, transactions.

## Providers

| Provider | Auth Method | What it does |
|----------|------------|--------------|
| Google | Token Vault (OAuth) | Sheets (preferences), Calendar, Gmail |
| Wise | Token Vault (OAuth) or .env fallback | Shared holiday fund, balance, payments |
| Twilio | .env API key | WhatsApp messaging |
| Tavily | .env API key | Web search for activities |
