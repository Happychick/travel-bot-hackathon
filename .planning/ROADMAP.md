# Roadmap: Andrew Travel Bot

**Created:** 2026-03-30
**Milestone:** v1.0 — Hackathon Submission (April 6, 2026)

## Phase Overview

| Phase | Name | Requirements | Status |
|-------|------|-------------|--------|
| 1 | Scaffolding + Storage + WhatsApp | INFRA-01..05, WA-01..03 | ⬚ Not Started |
| 2 | Auth0 Token Vault | AUTH-01..07 | ⬚ Not Started |
| 3 | Agent Core + Tools | AGENT-01..05, TRIP-03..06, BANK-01..03 | ⬚ Not Started |
| 4 | End-to-End Flow + Memory | TRIP-01..02, WA-04..05, MEM-01..02 | ⬚ Not Started |
| 5 | Deploy + Demo | INFRA-05, demo video, README | ⬚ Not Started |

## Phase Details

### Phase 1: Scaffolding + Storage + WhatsApp

**Goal:** Runnable FastAPI server with DuckDB from schema.yml, Twilio WhatsApp webhook receiving and sending messages.

**Requirements:** INFRA-01, INFRA-02, INFRA-03, INFRA-04, WA-01, WA-02, WA-03

**Key deliverables:**
- pyproject.toml with all dependencies
- config.py (Pydantic settings)
- schema.yml → DuckDB DDL → tables created on startup
- FastAPI app with /health and /whatsapp/webhook endpoints
- Twilio webhook handler (parse, validate, store in raw_messages)
- Outbound message sender with 1600-char chunking
- .mcp.json for Airbnb MCP server
- CLAUDE.md with project conventions

**Verify:** `uv sync && uv run uvicorn andrew_bot.main:app --port 8000` → health returns 200, ngrok + Twilio sandbox → echo bot works

---

### Phase 2: Auth0 Token Vault

**Goal:** Auth0 Token Vault integration securing Google, Revolut, Twilio, and Tavily credentials. Bot admin can connect accounts, agent fetches fresh tokens at runtime.

**Requirements:** AUTH-01, AUTH-02, AUTH-03, AUTH-04, AUTH-05, AUTH-06, AUTH-07

**Key deliverables:**
- auth/token_vault.py — Token Vault token exchange logic
- auth/routes.py — /auth/connect/{provider} and /auth/callback endpoints
- Support for 4 providers: Google, Revolut, Twilio, Tavily
- No raw tokens stored in the application

**Verify:** Complete Google OAuth flow → call Sheets API with Token Vault token → success

---

### Phase 3: Agent Core + Tools

**Goal:** Claude-powered agent with Tool Runner handling 11 tools, Airbnb MCP integration, and "Talk like Andrew" personality.

**Requirements:** AGENT-01, AGENT-02, AGENT-03, AGENT-04, AGENT-05, TRIP-03, TRIP-04, TRIP-05, TRIP-06, BANK-01, BANK-02, BANK-03

**Key deliverables:**
- agent/core.py — AndrewAgent class with tool_runner loop
- agent/personality.md — "Talk like Andrew" system prompt
- tools/accommodation.py — Airbnb MCP via async_mcp_tool()
- tools/preferences.py — Google Sheets read via Token Vault
- tools/banking.py — Revolut balance check via Token Vault
- tools/activities.py — Tavily web search
- tools/voting.py — Poll creation and tallying
- tools/messaging.py — Reminders and group messaging

**Verify:** Send WhatsApp messages → agent responds in character, uses tools correctly

---

### Phase 4: End-to-End Flow + Memory

**Goal:** Complete trip planning flow wired together: phases, preference form, voting, memory/learning.

**Requirements:** TRIP-01, TRIP-02, WA-04, WA-05, MEM-01, MEM-02

**Key deliverables:**
- agent/flows.py — Trip phase state machine
- agent/memory.py — Preference extraction and cross-trip retention
- Full webhook → agent → tools → sender pipeline
- Google Form link sending and response analysis
- Non-responder reminders

**Verify:** Full demo conversation: "let's plan!" → form → preferences → Airbnb search → vote → budget check

---

### Phase 5: Deploy + Demo

**Goal:** Deployed to Railway, demo video recorded, README with Auth0 Token Vault explanation.

**Requirements:** INFRA-05

**Key deliverables:**
- Dockerfile (Python 3.12 + Node.js 18)
- Railway deployment configuration
- 3-minute demo video script and recording
- README.md with architecture diagram and Auth0 Token Vault focus
- Devpost submission

**Verify:** Live demo accessible via Railway URL, video uploaded to Devpost

---
*Last updated: 2026-03-30 after initialization*
