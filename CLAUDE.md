# CLAUDE.md

## Project Overview

WhatsApp travel concierge agent ("Andrew") for group trip planning. Built for the Auth0 hackathon with Token Vault securing all third-party API access (Google, Revolut, Twilio, Tavily).

Stack: Python 3.12, FastAPI, Anthropic Tool Runner (beta), DuckDB, Twilio, Auth0 Token Vault.

## Commands

```bash
# Install dependencies
uv sync

# Run server locally
uv run uvicorn andrew_bot.main:app --port 8000 --reload

# Run tests
uv run pytest tests/ -v

# Run a single test
uv run pytest tests/test_storage.py::test_create_tables -v

# Lint
uv run ruff check src/ tests/
uv run ruff format --check src/ tests/
```

## Architecture

```
main.py (FastAPI)
  ├─ /health — liveness check
  ├─ /whatsapp/webhook — Twilio inbound messages
  ├─ config.py — pydantic-settings from .env
  ├─ storage/
  │   ├─ database.py — DuckDB init from schema.yml
  │   ├─ models.py — dataclasses for DB rows
  │   └─ queries.py — CRUD operations
  ├─ whatsapp/
  │   ├─ webhook.py — parse + validate Twilio requests
  │   └─ sender.py — outbound messages (1600-char chunking)
  ├─ agent/ (Phase 3)
  │   ├─ core.py — AndrewAgent with tool_runner loop
  │   └─ personality.md — system prompt
  └─ tools/ (Phase 3)
      ├─ accommodation.py — Airbnb MCP
      ├─ preferences.py — Google Sheets
      ├─ banking.py — Revolut
      ├─ activities.py — Tavily search
      └─ voting.py — Poll management
```

## Key Patterns

- **DuckDB schema:** `schema.yml` is the single source of truth for all table definitions. `database.py` reads the YAML and generates DDL.
- **Config:** All env vars loaded via `config.py` (pydantic-settings). Never import `os.environ` directly.
- **WhatsApp:** Twilio webhook validates requests with `RequestValidator`. All inbound messages stored in `raw_messages` before processing.
- **MCP:** Airbnb MCP server configured in `.mcp.json`, launched as subprocess.

## Database

DuckDB at `data/andrew_bot.db`. Schema defined in `schema.yml`. Tables: raw_messages, survey_responses, conversations, participants, votes, trip_options, budget, transactions.

## Dependencies

See `pyproject.toml`. Key packages: anthropic, fastapi, uvicorn, twilio, auth0-ai, auth0-python, google-api-python-client, httpx, tavily-python, pydantic-settings, duckdb, mcp, pyyaml.
