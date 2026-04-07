# Andrew Travel Bot

A WhatsApp concierge agent that helps friend groups plan their annual summer holiday in Europe. Built for the [Auth0 "Authorized to Act" Hackathon](https://authorizedtoact.devpost.com/).

## The Problem

Every year, friends scattered across Europe struggle to coordinate a group holiday. It takes weeks of back-and-forth in WhatsApp to agree on a destination, find accommodation everyone likes, collect money, and plan activities. Someone always forgets to respond. Someone always forgets to pay.

## The Solution

**Andrew** is an AI agent that lives in your WhatsApp group chat. He handles the entire trip planning flow:

1. **Collects preferences** via Google Forms — budget, dates, city vs. nature, activity level
2. **Suggests destinations** based on what everyone wants
3. **Finds accommodation** on Airbnb and presents 3-4 options
4. **Runs a vote** — everyone picks their favorite, Andrew announces the winner
5. **Manages the shared fund** via Wise — tracks who's paid and who hasn't
6. **Plans activities** at the destination
7. **Remembers preferences** across trips — gets better every year

Oh, and he has a *very* particular personality. He narrates everything dramatically, references phallic art sculptures at every opportunity, and is playfully aggressive when you haven't responded.

## Auth0 Token Vault Integration

**This is the core of the project.** Auth0 Token Vault secures all third-party API access. No raw OAuth tokens are ever stored in the application.

### How It Works

```
                    Auth0 Token Vault
                    ┌─────────────────┐
  Admin connects    │  Secure Token   │   Agent exchanges
  Google + Wise ──► │    Storage      │ ◄── at runtime
  (one-time OAuth)  │  (encrypted)    │     (RFC 8693)
                    └─────────────────┘
                            │
              ┌─────────────┼─────────────┐
              ▼             ▼             ▼
         Google APIs    Wise APIs    Future providers
         (Sheets,       (Balance,    (Airbnb, Spotify,
          Calendar,      Payments)    etc.)
          Gmail)
```

**The flow:**

1. **Admin connects once** — visits `/auth/login`, authenticates with Google/Wise via Auth0 Universal Login. Tokens stored in Token Vault.
2. **Agent exchanges at runtime** — when a tool needs to call Google Sheets, `token_vault.py` exchanges the stored Auth0 refresh token for a fresh provider access token using RFC 8693 Token Exchange.
3. **No raw tokens in code** — the application never sees or stores Google/Wise credentials. Only the Auth0 refresh token is kept (in an env var), and it can only be used via Token Vault exchange.

### Provider Strategy

| Provider | Auth Method | Why |
|----------|------------|-----|
| **Google** (Sheets, Calendar, Gmail) | Auth0 Token Vault | OAuth2 provider — full Token Vault integration |
| **Wise** (shared holiday fund) | Token Vault with .env fallback | OAuth2 when approved; API token fallback for sandbox |
| **Twilio** (WhatsApp messaging) | .env API key | API-key service, not OAuth2 — Token Vault only works with OAuth |

This is an honest engineering decision: Token Vault secures OAuth providers. API-key services use environment variables behind the same `get_credentials()` interface, so the agent code never knows the difference.

## Architecture

```
WhatsApp Message
    │
    ▼
┌─────────────────────────────────────────────────┐
│  FastAPI Server                                  │
│                                                  │
│  /whatsapp/webhook ──► Store in DB               │
│       │                                          │
│       ▼ (background)                             │
│  Find/create conversation                        │
│       │                                          │
│  Detect phase trigger ("let's plan!")             │
│       │                                          │
│  Load trip context (phase, participants, budget)  │
│       │                                          │
│       ▼                                          │
│  ┌──────────────────────────────┐                │
│  │  Claude Agent (tool_use)     │                │
│  │  System: personality.md      │                │
│  │  Context: trip state         │                │
│  │  Tools: 8 available          │                │
│  │  Max turns: 10               │                │
│  └──────────┬───────────────────┘                │
│             │                                    │
│     ┌───────┼───────┬──────────┐                 │
│     ▼       ▼       ▼          ▼                 │
│  Google   Wise    Tavily    Voting               │
│  Sheets   Balance  Search   Polls                │
│  (Token   (Token   (.env)   (DuckDB)             │
│   Vault)   Vault)                                │
│                                                  │
│  Response ──► WhatsApp sender (chunked)          │
└─────────────────────────────────────────────────┘
```

## Trip Planning Flow

```
idle ──► gathering ──► suggesting ──► voting ──► booked ──► activities ──► confirmed
              │                          │
              │                          └── can go back to suggesting
              │                              (if vote doesn't work out)
              └── "let's plan a trip!"
```

Each phase transition is triggered by natural language in the chat. The agent adapts its behavior based on the current phase.

## Tech Stack

- **Python 3.12** + **FastAPI** — async webhook server
- **Claude** (Anthropic) — AI agent with tool_use for autonomous decision-making
- **Auth0 Token Vault** — secure OAuth token storage and exchange
- **auth0-fastapi** — Connected Accounts flow for admin setup
- **DuckDB** — embedded analytics database (schema-driven from YAML)
- **Twilio** — WhatsApp Business API
- **Wise** — multi-currency shared holiday fund
- **Google APIs** — Sheets (preferences), Calendar, Gmail
- **Tavily** — web search for activities and destinations

## Setup

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- Auth0 account with Token Vault enabled
- Twilio account with WhatsApp sandbox
- Wise Business account (sandbox)
- Anthropic API key

### 1. Clone and install

```bash
git clone https://github.com/your-repo/andrew-travel-bot.git
cd andrew-travel-bot
uv sync
```

### 2. Configure Auth0 Token Vault

1. Create an Auth0 application (Machine to Machine, Python)
2. Enable Token Vault grant type in Advanced Settings > Grant Types
3. Activate My Account API (Applications > APIs)
4. Grant `create:me:connected_accounts` and `read:me:connected_accounts` scopes
5. Enable Multi-Resource Refresh Token for My Account API
6. Disable Refresh Token Rotation (Token Vault requirement)
7. Configure Google OAuth2 connection with Token Vault enabled + `offline_access`

### 3. Set environment variables

```bash
cp .env.example .env
# Fill in your values
```

### 4. Run locally

```bash
uv run uvicorn andrew_bot.main:app --port 8000 --reload
```

### 5. Connect admin accounts

Visit `http://localhost:8000/auth/setup` to connect Google via Token Vault.

### 6. Expose via ngrok (for WhatsApp webhook)

```bash
ngrok http 8000
# Set the ngrok URL as your Twilio webhook: https://xxx.ngrok.io/whatsapp/webhook
```

## Deploy to Railway

```bash
railway up
```

Set all `.env` variables in Railway's dashboard. The `railway.toml` and `Dockerfile` handle the rest.

## Running Tests

```bash
uv run pytest tests/ -v    # 63 tests
uv run ruff check src/     # lint
```

## Memory and Learning

Andrew remembers each participant's preferences across trips. Every survey response and conversation insight is stored in `learned_preferences_json` on the participant record. Next year, Andrew already knows Alice prefers beaches and Bob needs vegetarian restaurants.

## License

MIT
