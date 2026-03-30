# Requirements: Andrew Travel Bot

**Defined:** 2026-03-30
**Core Value:** Auth0 Token Vault as the secure authorization layer for all third-party API access

## v1 Requirements

Requirements for hackathon submission (April 6, 2026). Each maps to roadmap phases.

### Infrastructure

- [ ] **INFRA-01**: FastAPI app with health endpoint runs locally
- [ ] **INFRA-02**: DuckDB database initialized from schema.yml (single source of truth)
- [ ] **INFRA-03**: Pydantic settings configuration from .env file
- [ ] **INFRA-04**: Airbnb MCP server runs as subprocess with Python MCP client connection
- [ ] **INFRA-05**: Project deployable to Railway via Dockerfile (Python 3.12 + Node.js 18)

### Auth & Security

- [ ] **AUTH-01**: Auth0 Token Vault secures Google API credentials (Sheets/Forms scopes)
- [ ] **AUTH-02**: Auth0 Token Vault secures Revolut API credentials
- [ ] **AUTH-03**: Auth0 Token Vault secures Twilio API credentials
- [ ] **AUTH-04**: Auth0 Token Vault secures Tavily API credentials
- [ ] **AUTH-05**: Bot admin can connect accounts via /auth/connect/{provider} flow
- [ ] **AUTH-06**: OAuth callback at /auth/callback stores tokens in Token Vault
- [ ] **AUTH-07**: Agent fetches fresh tokens from Token Vault at runtime (no raw tokens stored)

### WhatsApp Integration

- [ ] **WA-01**: Twilio webhook receives inbound WhatsApp messages
- [ ] **WA-02**: All messages stored in raw_messages DuckDB table
- [ ] **WA-03**: Bot sends outbound WhatsApp messages via Twilio (1600-char chunking)
- [ ] **WA-04**: Bot can send Google Form link to group
- [ ] **WA-05**: Bot sends reminders to non-responders

### Agent Core

- [ ] **AGENT-01**: Claude-powered agent using Anthropic Tool Runner (beta) with @beta_tool decorators
- [ ] **AGENT-02**: "Talk like Andrew" personality loaded from personality.md into system prompt
- [ ] **AGENT-03**: Dynamic system prompt includes trip phase, participants, budget context
- [ ] **AGENT-04**: Agent handles 11 tools (search, preferences, banking, activities, voting, messaging)
- [ ] **AGENT-05**: Airbnb MCP tools bridged via async_mcp_tool() helper

### Trip Planning Flow

- [ ] **TRIP-01**: Trip phases: idle → gathering → suggesting → voting → booking → activities → confirmed
- [ ] **TRIP-02**: Preference collection reads Google Form responses via Sheets API
- [ ] **TRIP-03**: Agent suggests 2-3 destinations based on aggregated preferences
- [ ] **TRIP-04**: Airbnb accommodation search returns 3-4 options with details
- [ ] **TRIP-05**: Voting mechanism: numbered options → reply → tally → announce winner
- [ ] **TRIP-06**: Activity search via Tavily web search

### Budget & Banking

- [ ] **BANK-01**: Check Revolut shared account balance via Token Vault
- [ ] **BANK-02**: Track spending in transactions DuckDB table
- [ ] **BANK-03**: Ping participants who haven't paid

### Memory & Learning

- [ ] **MEM-01**: Store participant preferences in learned_preferences_json (cross-trip retention)
- [ ] **MEM-02**: Extract preferences from conversation history and form responses

## v2 Requirements

Deferred to post-hackathon.

- **V2-01**: Real Airbnb booking execution (when authenticated API available)
- **V2-02**: Real Revolut payment processing (production API)
- **V2-03**: Multi-language bot responses
- **V2-04**: Post-trip feedback collection and preference refinement
- **V2-05**: Activity booking execution (not just search)
- **V2-06**: Multi-agent architecture (orchestrator + specialist sub-agents)

## Out of Scope

| Feature | Reason |
|---------|--------|
| Per-user OAuth connections | Only bot admin connects — simplifies auth model |
| Actual Airbnb booking | MCP server is search-only; booking requires authenticated session |
| Real money movement | Revolut sandbox only for hackathon |
| Mobile/web frontend | WhatsApp is the only interface |
| Multi-language responses | English only for hackathon scope |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| INFRA-01..05 | Phase 1: Scaffolding + Storage | Pending |
| AUTH-01..07 | Phase 2: Auth0 Token Vault | Pending |
| WA-01..05 | Phase 1: Scaffolding + Storage | Pending |
| AGENT-01..05 | Phase 3: Agent Core + Tools | Pending |
| TRIP-01..06 | Phase 3-4: Agent + Flow | Pending |
| BANK-01..03 | Phase 3-4: Tools + Flow | Pending |
| MEM-01..02 | Phase 4: End-to-End Flow | Pending |

---
*Last updated: 2026-03-30 after initialization*
