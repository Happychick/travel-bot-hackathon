---
phase: 1
plan: 1
name: "Project Scaffolding"
wave: 1
depends_on: []
files_modified:
  - pyproject.toml
  - .python-version
  - .env.example
  - .gitignore
  - .mcp.json
  - CLAUDE.md
  - src/andrew_bot/__init__.py
  - src/andrew_bot/config.py
  - src/andrew_bot/main.py
  - data/.gitkeep
requirements: [INFRA-01, INFRA-03]
autonomous: true
---

# Plan 1-1: Project Scaffolding

## Objective
Deliver a runnable FastAPI project with health endpoint, Pydantic-settings config, and all boilerplate files so that Plans 1-2 and 1-3 can build on a working foundation.

## must_haves
- [ ] `uv sync` installs all dependencies without errors
- [ ] `uv run uvicorn andrew_bot.main:app --port 8000` starts and GET /health returns `{"status": "ok"}`
- [ ] `config.py` loads all env vars via pydantic-settings with correct defaults
- [ ] `.mcp.json` configures Airbnb MCP server
- [ ] `CLAUDE.md` documents project commands and architecture

## Tasks

<task name="python-version">
<read_first>
- (none — new project)
</read_first>

<action>
Create `.python-version` with content:

```
3.12
```
</action>

<acceptance_criteria>
- File exists at project root with `3.12`
</acceptance_criteria>

<verify>
cat /Users/christinastejskalova/Andrew-Travel-Bot/.python-version | grep -q "3.12"
</verify>
</task>

<task name="pyproject-toml">
<read_first>
- (none — new project)
</read_first>

<action>
Create `pyproject.toml`:

```toml
[project]
name = "andrew-bot"
version = "0.1.0"
description = "WhatsApp travel concierge agent powered by Claude and Auth0 Token Vault"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
    "anthropic>=0.84.0",
    "fastapi>=0.115.0",
    "uvicorn>=0.34.0",
    "twilio>=9.0.0",
    "auth0-ai>=0.1.0",
    "auth0-python>=4.0.0",
    "google-api-python-client>=2.0.0",
    "google-auth-oauthlib>=1.0.0",
    "httpx>=0.27.0",
    "tavily-python>=0.5.0",
    "pydantic-settings>=2.0",
    "duckdb>=1.0.0",
    "python-multipart>=0.0.9",
    "mcp>=1.0.0",
    "pyyaml>=6.0",
]

[dependency-groups]
dev = [
    "pytest>=8.0",
    "ruff>=0.8.0",
    "httpx>=0.27.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/andrew_bot"]

[tool.ruff]
target-version = "py312"
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "N", "UP"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```
</action>

<acceptance_criteria>
- `uv sync` exits 0
- All 15 runtime deps present
- Dev deps include pytest, ruff, httpx
</acceptance_criteria>

<verify>
grep -q 'name = "andrew-bot"' /Users/christinastejskalova/Andrew-Travel-Bot/pyproject.toml
grep -q "anthropic>=0.84.0" /Users/christinastejskalova/Andrew-Travel-Bot/pyproject.toml
grep -q "duckdb>=1.0.0" /Users/christinastejskalova/Andrew-Travel-Bot/pyproject.toml
grep -q "twilio>=9.0.0" /Users/christinastejskalova/Andrew-Travel-Bot/pyproject.toml
</verify>
</task>

<task name="gitignore">
<read_first>
- (none)
</read_first>

<action>
Create `.gitignore`:

```
__pycache__/
*.py[cod]
*.egg-info/
dist/
build/
.venv/
.env
data/*.db
data/*.db.wal
.ruff_cache/
.pytest_cache/
.mypy_cache/
*.log
```
</action>

<acceptance_criteria>
- `.env` and `data/*.db` are ignored
- `__pycache__` is ignored
</acceptance_criteria>

<verify>
grep -q ".env" /Users/christinastejskalova/Andrew-Travel-Bot/.gitignore
grep -q "data/\*.db" /Users/christinastejskalova/Andrew-Travel-Bot/.gitignore
</verify>
</task>

<task name="env-example">
<read_first>
- (none)
</read_first>

<action>
Create `.env.example` with all config vars and their defaults/placeholders:

```bash
# Auth0
AUTH0_DOMAIN=your-tenant.auth0.com
AUTH0_CLIENT_ID=your-client-id
AUTH0_CLIENT_SECRET=your-client-secret
AUTH0_AUDIENCE=https://your-api-audience

# Twilio
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your-auth-token
TWILIO_WHATSAPP_FROM=whatsapp:+14155238886

# Anthropic
ANTHROPIC_API_KEY=sk-ant-xxxx
CLAUDE_MODEL=claude-opus-4-6

# Tavily
TAVILY_API_KEY=tvly-xxxx

# Google
GOOGLE_SHEETS_SPREADSHEET_ID=your-spreadsheet-id

# Revolut
REVOLUT_SANDBOX_URL=https://sandbox-b2b.revolut.com/api/1.0

# Database
DB_PATH=data/andrew_bot.db
```
</action>

<acceptance_criteria>
- All 12 env vars present with sensible placeholders/defaults
</acceptance_criteria>

<verify>
grep -q "AUTH0_DOMAIN" /Users/christinastejskalova/Andrew-Travel-Bot/.env.example
grep -q "TWILIO_ACCOUNT_SID" /Users/christinastejskalova/Andrew-Travel-Bot/.env.example
grep -q "DB_PATH" /Users/christinastejskalova/Andrew-Travel-Bot/.env.example
</verify>
</task>

<task name="mcp-json">
<read_first>
- (none)
</read_first>

<action>
Create `.mcp.json`:

```json
{
  "mcpServers": {
    "airbnb": {
      "command": "npx",
      "args": ["-y", "@openbnb/mcp-server-airbnb"]
    }
  }
}
```
</action>

<acceptance_criteria>
- Valid JSON with airbnb MCP server config
- Uses `npx -y` for zero-install execution
</acceptance_criteria>

<verify>
python3 -c "import json; d=json.load(open('/Users/christinastejskalova/Andrew-Travel-Bot/.mcp.json')); assert 'airbnb' in d['mcpServers']"
</verify>
</task>

<task name="data-directory">
<read_first>
- (none)
</read_first>

<action>
Create `data/.gitkeep` (empty file) so the `data/` directory is tracked by git but the DB files inside are ignored.
</action>

<acceptance_criteria>
- `data/` directory exists
- `data/.gitkeep` exists
</acceptance_criteria>

<verify>
test -f /Users/christinastejskalova/Andrew-Travel-Bot/data/.gitkeep
</verify>
</task>

<task name="init-files">
<read_first>
- (none)
</read_first>

<action>
Create `src/andrew_bot/__init__.py`:

```python
"""Andrew Travel Bot — WhatsApp concierge for group trip planning."""
```
</action>

<acceptance_criteria>
- File exists and is importable
</acceptance_criteria>

<verify>
test -f /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/__init__.py
</verify>
</task>

<task name="config-py">
<read_first>
- (none)
</read_first>

<action>
Create `src/andrew_bot/config.py`:

```python
"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    # Auth0
    auth0_domain: str = ""
    auth0_client_id: str = ""
    auth0_client_secret: str = ""
    auth0_audience: str = ""

    # Twilio
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = "whatsapp:+14155238886"

    # Anthropic
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-4-6"

    # Tavily
    tavily_api_key: str = ""

    # Google
    google_sheets_spreadsheet_id: str = ""

    # Revolut
    revolut_sandbox_url: str = "https://sandbox-b2b.revolut.com/api/1.0"

    # Database
    db_path: str = "data/andrew_bot.db"


def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
```
</action>

<acceptance_criteria>
- `Settings` class has all 12 fields with correct defaults
- `get_settings()` callable without .env file (uses defaults/empty strings)
- `twilio_whatsapp_from` defaults to `whatsapp:+14155238886`
- `claude_model` defaults to `claude-opus-4-6`
- `db_path` defaults to `data/andrew_bot.db`
</acceptance_criteria>

<verify>
grep -q "class Settings" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/config.py
grep -q "twilio_whatsapp_from" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/config.py
grep -q 'db_path: str = "data/andrew_bot.db"' /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/config.py
</verify>
</task>

<task name="main-py">
<read_first>
- src/andrew_bot/config.py (just created)
</read_first>

<action>
Create `src/andrew_bot/main.py`:

```python
"""FastAPI application entrypoint."""

from fastapi import FastAPI

app = FastAPI(title="Andrew Travel Bot", version="0.1.0")


@app.get("/health")
async def health() -> dict:
    """Health check endpoint."""
    return {"status": "ok"}
```

Keep it minimal. The WhatsApp webhook and DB init will be wired in by Plans 1-2 and 1-3.
</action>

<acceptance_criteria>
- `uv run uvicorn andrew_bot.main:app --port 8000` starts without errors
- GET /health returns `{"status": "ok"}` with HTTP 200
</acceptance_criteria>

<verify>
grep -q "FastAPI" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/main.py
grep -q "/health" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/main.py
grep -q '"status": "ok"' /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/main.py
</verify>
</task>

<task name="claude-md">
<read_first>
- (none)
</read_first>

<action>
Create `CLAUDE.md` at project root:

```markdown
# CLAUDE.md

## Project Overview

WhatsApp travel concierge agent ("Andrew") for group trip planning. Built for the Auth0 hackathon with Token Vault securing all third-party API access (Google, Revolut, Twilio, Tavily).

Stack: Python 3.12, FastAPI, Anthropic Tool Runner (beta), DuckDB, Twilio, Auth0 Token Vault.

## Commands

\```bash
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
\```

## Architecture

\```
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
\```

## Key Patterns

- **DuckDB schema:** `schema.yml` is the single source of truth for all table definitions. `database.py` reads the YAML and generates DDL.
- **Config:** All env vars loaded via `config.py` (pydantic-settings). Never import `os.environ` directly.
- **WhatsApp:** Twilio webhook validates requests with `RequestValidator`. All inbound messages stored in `raw_messages` before processing.
- **MCP:** Airbnb MCP server configured in `.mcp.json`, launched as subprocess.

## Database

DuckDB at `data/andrew_bot.db`. Schema defined in `schema.yml`. Tables: raw_messages, survey_responses, conversations, participants, votes, trip_options, budget, transactions.

## Dependencies

See `pyproject.toml`. Key packages: anthropic, fastapi, uvicorn, twilio, auth0-ai, auth0-python, google-api-python-client, httpx, tavily-python, pydantic-settings, duckdb, mcp, pyyaml.
\```
</action>

<acceptance_criteria>
- `CLAUDE.md` exists at project root
- Contains commands section with uv sync, uvicorn, pytest, ruff
- Contains architecture overview
</acceptance_criteria>

<verify>
grep -q "uv sync" /Users/christinastejskalova/Andrew-Travel-Bot/CLAUDE.md
grep -q "uvicorn andrew_bot.main:app" /Users/christinastejskalova/Andrew-Travel-Bot/CLAUDE.md
</verify>
</task>

## Verification

Run the full verification sequence:

```bash
cd /Users/christinastejskalova/Andrew-Travel-Bot
uv sync
uv run python -c "from andrew_bot.config import get_settings; s = get_settings(); assert s.db_path == 'data/andrew_bot.db'"
uv run uvicorn andrew_bot.main:app --port 8000 &
sleep 2
curl -s http://localhost:8000/health | python3 -c "import sys,json; d=json.load(sys.stdin); assert d=={'status':'ok'}"
kill %1
echo "Plan 1-1 PASSED"
```
