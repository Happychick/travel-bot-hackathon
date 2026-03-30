# Andrew Travel Bot

## What This Is

A WhatsApp concierge agent ("Andrew") that lives in a friend group chat and handles end-to-end summer holiday planning — collecting preferences via Google Forms, searching Airbnb for accommodation, managing a shared Revolut fund, planning activities, and voting on options. Built for the "Authorized to Act: Auth0 for AI Agents" hackathon with Auth0 Token Vault securing all third-party API access.

## Core Value

**Auth0 Token Vault as the secure authorization layer** — the agent never holds raw API tokens. Every third-party API call (Google, Revolut, Twilio, Tavily) goes through Token Vault with proper consent flows. This is the hackathon's judging centerpiece.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] WhatsApp group chat integration via Twilio (inbound webhook + outbound messaging)
- [ ] Auth0 Token Vault securing ALL third-party API credentials (Google, Revolut, Twilio, Tavily)
- [ ] Preference collection via Google Forms (user creates form, bot sends link + reads responses)
- [ ] Accommodation search via Airbnb MCP server (search + listing details)
- [ ] Present 3-4 accommodation options to group for voting
- [ ] Shared Revolut account balance checking and payment tracking
- [ ] Activity search and suggestion via Tavily web search
- [ ] Voting mechanism (numbered options → participants reply → tally → announce winner)
- [ ] Budget tracking with non-payer reminders
- [ ] "Talk like Andrew" personality with phallic art sculpture references
- [ ] Memory/learning system for cross-trip preference retention
- [ ] DuckDB storage with YAML-enforced schema
- [ ] Claude-powered agent using Anthropic Tool Runner (beta) with @beta_tool decorators

### Out of Scope

- Per-user OAuth connections — only bot admin connects Google + Revolut (simplifies auth model)
- Actual Airbnb booking execution — MCP server is search-only; booking is guided/manual
- Real payment processing — Revolut sandbox only; balance checking and payment tracking
- Multi-language bot responses — English only for hackathon
- Mobile app or web frontend — WhatsApp is the only interface

## Context

- **Hackathon:** "Authorized to Act: Auth0 for AI Agents" on Devpost. Deadline: April 6, 2026.
- **Judging criteria:** Security model, user control, Token Vault implementation quality, design, potential impact
- **Prize pool:** $10,000 total ($5,000 grand prize)
- **Existing work:** Trading Agent project uses Claude tool_use pattern in `ai_strategy.py` — reusable for the agent loop
- **Friends group:** Scattered across the world, always within Europe for holidays
- **Andrew personality:** A specific friend whose speaking style and humor will be captured in `personality.md`
- **Google Forms:** User creates the form manually with fields: budget range, location preference (city/countryside/beach/mountain), activity level (relaxed/moderate/active), available dates, dietary needs

## Constraints

- **Timeline:** Must be demo-ready by April 6, 2026 (one week)
- **Mandatory tech:** Auth0 Token Vault required for prize eligibility
- **WhatsApp:** Twilio sandbox only — no real group chats, simulated with multiple individual users
- **Airbnb:** No official API — using unofficial MCP server (@openbnb/mcp-server-airbnb) which scrapes
- **Revolut:** Sandbox environment only — no real money movement
- **Budget:** Operational costs ~$10-20/month (WhatsApp messages + LLM tokens + hosting)
- **Stack:** Python 3.12, FastAPI, Anthropic SDK (tool_runner beta), DuckDB, Twilio, Auth0

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Anthropic Tool Runner (beta) over Agent SDK | Tool Runner is lighter for webhook servers, no CLI dependency, has MCP helpers. Agent SDK wraps CLI, adds process overhead. | — Pending |
| DuckDB over SQLite | Better analytics for preference analysis and spending summaries. User preference. | — Pending |
| YAML schema file for DB tables | User has had issues with table definitions drifting. Single source of truth prevents this. | — Pending |
| Auth0 Token Vault for ALL APIs (not just 2) | Stronger hackathon demo showing 4-5 Token Vault connections. Judges evaluate Token Vault implementation quality. | — Pending |
| Google Forms (not Sheets) for preferences | User creates form, bot sends link and reads responses. Simpler UX for participants. | — Pending |
| One Revolut account (not per-user) | Bot just needs balance checking and payment tracking. No need for each user to connect. | — Pending |
| GSD framework for development | Structured spec-driven development with parallel execution. Good for hackathon pace. | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd:transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-03-30 after initialization*
