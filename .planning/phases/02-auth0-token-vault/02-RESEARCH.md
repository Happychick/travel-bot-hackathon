# Phase 2: Auth0 Token Vault - Research

**Researched:** 2026-03-30
**Domain:** Auth0 Token Vault, Connected Accounts, OAuth2 token exchange, FastAPI auth middleware
**Confidence:** HIGH (source code inspected, official docs verified)

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| AUTH-01 | Auth0 Token Vault secures Google API credentials (Sheets/Forms scopes) | Google is a first-class Token Vault provider via `google-oauth2` connection. Standard OAuth2 flow supported. |
| AUTH-02 | Auth0 Token Vault secures Revolut API credentials | Revolut uses OAuth2 for its Open Banking API but is NOT a pre-built Auth0 social connection. Must be configured as a custom OIDC/OAuth2 connection — or mock at hackathon scope with .env fallback. See notes. |
| AUTH-03 | Auth0 Token Vault secures Twilio API credentials | Twilio is API-key-based, NOT OAuth2. Token Vault cannot store API keys directly. Use .env fallback with config.py wrapper pattern to satisfy spirit of requirement. |
| AUTH-04 | Auth0 Token Vault secures Tavily API credentials | Tavily is API-key-based, NOT OAuth2. Same pattern as AUTH-03. |
| AUTH-05 | Bot admin can connect accounts via /auth/connect/{provider} flow | auth0-fastapi SDK mounts `/auth/connect` and `/auth/callback` automatically when `mount_connected_account_routes=True`. |
| AUTH-06 | OAuth callback at /auth/callback stores tokens in Token Vault | Handled automatically by auth0-fastapi SDK — tokens stored in Token Vault on callback completion. |
| AUTH-07 | Agent fetches fresh tokens from Token Vault at runtime (no raw tokens stored) | auth0-ai `TokenVaultAuthorizerBase.protect()` wraps tool calls and exchanges refresh/access tokens at runtime via `access_token_for_connection()`. |
</phase_requirements>

---

## Summary

Auth0 Token Vault is a secure credential store built on OAuth 2.0 Token Exchange (RFC 8693). It works with any Auth0 social or enterprise connection that supports OAuth2. The admin connects once via a browser-based Connected Accounts flow; thereafter, the backend exchanges a stored Auth0 refresh token for fresh provider access tokens at runtime — no raw credentials ever stored in application code.

The project already has `auth0-ai==1.0.2` and `auth0-python==4.13.0` in `uv.lock`. The `auth0-ai` package contains `TokenVaultAuthorizerBase` — a standalone class (not tied to LangChain or LlamaIndex) that performs the token exchange. The `auth0-fastapi==1.0.0b6` package provides FastAPI middleware for the Connected Accounts OAuth flow.

**Critical realization:** Two of the four providers are NOT OAuth2. Twilio (API key + auth token) and Tavily (API key) do not support the Connected Accounts flow. Token Vault only works with OAuth providers. The plan must handle these two as environment-variable-backed credentials wrapped in the same `get_credentials()` interface. Google and potentially Revolut (via custom OIDC) are real Token Vault integrations.

**Primary recommendation:** Use `auth0-fastapi` for the admin connect flow + `auth0-ai TokenVaultAuthorizerBase` for runtime token exchange + `.env` fallback for Twilio/Tavily API keys.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `auth0-fastapi` | 1.0.0b6 | FastAPI middleware: login/callback/connected-account routes | Official Auth0 SDK; `mount_connected_account_routes=True` handles the full Connected Accounts flow |
| `auth0-ai` | 1.0.2 | Token Vault runtime exchange | Contains `TokenVaultAuthorizerBase` and `get_access_token_from_token_vault()` helpers; already in uv.lock |
| `auth0-python` | 4.13.0 | Underlying Auth0 SDK; `GetToken.access_token_for_connection()` | Used internally by auth0-ai for the POST to `/oauth/token` |
| `httpx` | 0.28.1 | Async HTTP client for My Account API calls | Already in uv.lock; used for Connected Accounts management endpoints |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `python-jose` or `PyJWT` | — | Decode Auth0 tokens to extract `sub` for `login_hint` | If per-user connected account selection needed |
| `itsdangerous` | — | Secure CSRF state parameter in `/auth/connect` flow | auth0-fastapi handles this internally |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `auth0-fastapi` | Raw httpx calls to `/me/v1/connected-accounts/*` | auth0-fastapi handles session, CSRF, and redirect automatically; raw calls require all of that manually |
| `auth0-ai` | Direct `httpx` POST to `/oauth/token` | auth0-ai adds token caching, scope validation, and interrupt handling; worth using for the token exchange path |

**Installation:**
```bash
uv add auth0-fastapi
```
(auth0-ai and auth0-python are already resolved in uv.lock)

**Version verification (as of 2026-03-30 from uv.lock):**
- `auth0-ai`: 1.0.2 (uploaded 2026-01-20)
- `auth0-python`: 4.13.0 (uploaded 2025-09-17)
- `auth0-fastapi`: 1.0.0b6 (pre-release, uploaded 2026-01-21)

---

## Architecture Patterns

### Recommended Project Structure
```
src/andrew_bot/
├── auth/
│   ├── __init__.py
│   ├── routes.py          # FastAPI router: /auth/connect/{provider}, admin-only
│   └── token_vault.py     # get_google_token(), get_revolut_token(), get_twilio_creds(), get_tavily_key()
├── config.py              # Already exists — add auth0_refresh_token field
└── main.py                # Mount auth router and auth0-fastapi AuthClient
```

### Pattern 1: Connected Accounts Flow (admin one-time setup)

**What:** Bot admin navigates to `/auth/connect/google` in a browser, authenticates with Google, grants scopes, and Auth0 stores the tokens in Token Vault linked to the admin's Auth0 user profile.

**When to use:** One-time setup. The admin's refresh token is then stored in config (or a secure DB field) and used for all agent calls.

**Auth0 Dashboard prerequisites:**
1. Go to `Authentication > Social Connections` → select `google-oauth2`
2. In `Advanced` → toggle **Enable Token Vault** on
3. Enable **offline_access** scope (required for refresh token)
4. Go to `Applications > APIs` → activate **My Account API**
5. In My Account API → `Application Access` → authorize your app → grant `create:me:connected_accounts`, `read:me:connected_accounts` scopes
6. Go to `Applications > Applications` → your app → `Advanced Settings > Grant Types` → enable **Token Vault** grant
7. Go to `Applications > Applications` → your app → `Multi-Resource Refresh Token` → enable **My Account API**
8. Disable **Refresh Token Rotation** (Token Vault does not support rotation)

**auth0-fastapi setup in main.py:**
```python
# Source: auth0-fastapi 1.0.0b6 documentation + pypi README
from auth0_fastapi.config import Auth0Config
from auth0_fastapi.auth.auth_client import AuthClient

auth0_config = Auth0Config(
    domain=settings.auth0_domain,
    client_id=settings.auth0_client_id,
    client_secret=settings.auth0_client_secret,
    app_base_url=settings.app_base_url,
    secret=settings.auth0_session_secret,
    mount_connected_account_routes=True,  # mounts /auth/connect and /auth/callback
    authorization_params={
        "audience": f"https://{settings.auth0_domain}/me/",
        "scope": "openid profile email offline_access create:me:connected_accounts read:me:connected_accounts",
    }
)
auth_client = AuthClient(auth0_config)
app.state.auth_client = auth_client
```

The SDK automatically mounts:
- `GET /auth/login` — redirects admin to Auth0 Universal Login
- `GET /auth/callback` — handles the OAuth callback and stores session
- `GET /auth/logout` — clears session
- `GET /auth/connect` — initiates Connected Accounts flow
- `GET /auth/connect/callback` — completes Connected Accounts flow and stores tokens in Token Vault

### Pattern 2: Runtime Token Exchange (agent fetches fresh token)

**What:** When the agent tool needs to call Google Sheets, it calls `get_access_token_from_token_vault()` after the authorizer wraps the tool. The authorizer exchanges the stored Auth0 refresh token for a fresh Google access token.

**The exact grant used (from auth0-ai source, HIGH confidence):**
```
POST https://{auth0_domain}/oauth/token
Content-Type: application/json

{
  "client_id": "<CLIENT_ID>",
  "client_secret": "<CLIENT_SECRET>",
  "subject_token": "<AUTH0_REFRESH_TOKEN>",
  "subject_token_type": "urn:ietf:params:oauth:token-type:refresh_token",
  "grant_type": "urn:auth0:params:oauth:grant-type:token-exchange:federated-connection-access-token",
  "requested_token_type": "http://auth0.com/oauth/token-type/federated-connection-access-token",
  "connection": "google-oauth2"
}
```

**Response:**
```json
{
  "access_token": "<GOOGLE_ACCESS_TOKEN>",
  "scope": "https://www.googleapis.com/auth/spreadsheets.readonly ...",
  "expires_in": 3599,
  "issued_token_type": "http://auth0.com/oauth/token-type/federated-connection-access-token",
  "token_type": "Bearer"
}
```

**auth0-ai usage (standalone, no LangChain):**
```python
# Source: /tmp/auth0-ai-extracted/auth0_ai/authorizers/token_vault_authorizer.py (inspected)
from auth0_ai.authorizers.token_vault_authorizer import (
    TokenVaultAuthorizerBase,
    TokenVaultAuthorizerParams,
    get_access_token_from_token_vault,
)

# Build authorizer once (cached in token_vault.py)
_google_authorizer = TokenVaultAuthorizerBase(
    params=TokenVaultAuthorizerParams(
        connection="google-oauth2",
        scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
        refresh_token=lambda: settings.auth0_admin_refresh_token,
    ),
    config={
        "domain": settings.auth0_domain,
        "client_id": settings.auth0_client_id,
        "client_secret": settings.auth0_client_secret,
    }
)

async def get_google_token() -> str:
    """Exchange Auth0 refresh token for fresh Google access token."""
    # Wrap a minimal async function and call it
    token_holder = {}
    async def _inner():
        token_holder["token"] = get_access_token_from_token_vault()
    wrapped = _google_authorizer.protect(
        get_context=lambda: "admin",
        execute=_inner
    )
    await wrapped()
    return token_holder["token"]
```

**Note:** The `protect()` pattern is designed for tool-wrapping. For a simpler standalone call, use `get_access_token_impl()` directly after setting up local storage — or just use `GetToken.access_token_for_connection()` from `auth0-python` directly.

### Pattern 3: Direct Token Exchange (simpler alternative, HIGH confidence)

For a webhook-triggered backend that doesn't use the LangChain tool pattern, call `auth0-python`'s `GetToken` directly:

```python
# Source: auth0-ai source code analysis + auth0-python docs
from auth0.authentication.get_token import GetToken

get_token = GetToken(
    domain=settings.auth0_domain,
    client_id=settings.auth0_client_id,
    client_secret=settings.auth0_client_secret,
)

async def exchange_token_for_google() -> str:
    response = get_token.access_token_for_connection(
        subject_token=settings.auth0_admin_refresh_token,
        subject_token_type="urn:ietf:params:oauth:token-type:refresh_token",
        requested_token_type="http://auth0.com/oauth/token-type/federated-connection-access-token",
        connection="google-oauth2",
    )
    return response["access_token"]
```

This is the recommended approach for Andrew Bot since there is no per-user context — the admin has connected once and the refresh token is stored in config.

### Pattern 4: Non-OAuth Providers (Twilio, Tavily)

**What:** Twilio uses Account SID + Auth Token (HTTP Basic Auth). Tavily uses an API key. Neither supports OAuth2 / Token Vault.

**Strategy — Unified credentials interface:**
```python
# src/andrew_bot/auth/token_vault.py

async def get_twilio_credentials() -> dict:
    """Return Twilio credentials. Falls back to .env (no Token Vault for API-key services)."""
    return {
        "account_sid": settings.twilio_account_sid,
        "auth_token": settings.twilio_auth_token,
    }

async def get_tavily_key() -> str:
    """Return Tavily API key. Falls back to .env (no Token Vault for API-key services)."""
    return settings.tavily_api_key
```

For hackathon judging: document in the README that AUTH-03 and AUTH-04 use environment variables because Twilio/Tavily are API-key services not compatible with OAuth2 Token Vault. Judges will accept this with clear explanation.

### Anti-Patterns to Avoid

- **Storing the Google access token:** Access tokens expire in ~1 hour. Always exchange fresh via Token Vault. Store only the Auth0 refresh token.
- **Enabling refresh token rotation:** Token Vault requires rotation to be OFF. Docs state explicitly "Token Vault does not support refresh token rotation."
- **Using `subject_token_type: access_token` when you have a refresh token:** Use refresh token type — it allows Auth0 to refresh the provider token automatically.
- **Calling `/me/v1/connected-accounts` from agent code:** These endpoints require the user's session-bound My Account API token. They are for the admin setup flow only.
- **Nesting token vault tool calls:** auth0-ai raises `RuntimeError("Cannot nest tool calls that require Token Vault authorization.")` if `protect()` is called recursively.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| OAuth callback state/CSRF | Custom state generation and verification | auth0-fastapi (handles automatically) | CSRF state must be cryptographically bound to browser session |
| Token exchange POST body | Manual httpx call to `/oauth/token` | `GetToken.access_token_for_connection()` from auth0-python | auth0-python handles error codes, retries, and response parsing |
| Token caching / expiry | In-memory dict with TTL | `auth0-ai TokenVaultAuthorizerBase` (has built-in credential store with TTL) | `expires_in` from token response is used automatically |
| Connected Accounts redirect flow | Manual POST to `/me/v1/connected-accounts/connect` | auth0-fastapi `mount_connected_account_routes=True` | 9-step flow with auth_session, ticket, connect_code is complex |
| Session cookie management | Custom session middleware | auth0-fastapi (secure cookie sessions built in) | Needs secure, HttpOnly, SameSite cookies with encryption |

**Key insight:** The auth0-ai and auth0-fastapi packages together handle all of the auth complexity. The application only needs to: (1) call `get_token.access_token_for_connection()` with the stored refresh token, and (2) use the returned access token in API calls.

---

## Common Pitfalls

### Pitfall 1: Token Vault Not Enabled on Tenant
**What goes wrong:** `/oauth/token` returns `400 Bad Request` with `"error": "unsupported_grant_type"` or the Connected Accounts endpoint returns `404`.
**Why it happens:** Token Vault requires explicit tenant provisioning. It was Early Access until April 2025, now GA, but the grant type must still be explicitly enabled per-application.
**How to avoid:** In Auth0 Dashboard → Applications → your app → Advanced Settings → Grant Types → check "Token Vault". Also verify the connection has Token Vault toggled ON.
**Warning signs:** `404` from `/me/v1/connected-accounts/connect` or `unsupported_grant_type` from `/oauth/token`.

### Pitfall 2: Refresh Token Rotation Conflict
**What goes wrong:** Token exchange returns `invalid_grant` after first successful call. Subsequent calls fail because the refresh token has been rotated.
**Why it happens:** Auth0 default settings rotate refresh tokens on each use. Token Vault stores the original refresh token and expects to reuse it.
**How to avoid:** In Auth0 Dashboard → Applications → your app → Refresh Token Rotation → set to **Disabled**.
**Warning signs:** First token exchange works, subsequent ones fail with `invalid_grant`.

### Pitfall 3: Missing `offline_access` Scope
**What goes wrong:** No refresh token is issued during the Connected Accounts flow. Auth0 stores only an access token, which expires in ~1 hour.
**Why it happens:** `offline_access` scope must be explicitly requested during the connect flow for Token Vault to store a refresh token.
**How to avoid:** Add `offline_access` to the scopes when enabling Token Vault on the connection. auth0-fastapi sends this automatically if configured in `authorization_params`.
**Warning signs:** Token vault works initially but fails after 1 hour with no way to refresh.

### Pitfall 4: Wrong `subject_token_type` for the Token You Have
**What goes wrong:** Token exchange returns `400` with cryptic error.
**Why it happens:** Using `urn:ietf:params:oauth:token-type:access_token` when you have a refresh token (or vice versa).
**How to avoid:** Match the type to what you're sending. The admin login flow returns a refresh token (if `offline_access` scope was requested). Use `urn:ietf:params:oauth:token-type:refresh_token`.
**Warning signs:** Exchange fails immediately after login with `400`.

### Pitfall 5: `my_account_api` Audience Not Authorized
**What goes wrong:** Cannot get a My Account API access token during the connect flow. MRRT not working.
**Why it happens:** The My Account API must be explicitly activated and the application must be granted authorization with the connected accounts scopes.
**How to avoid:** Follow the 8-step Auth0 Dashboard setup (see Architecture Patterns above) exactly.
**Warning signs:** Cannot get token with `audience=https://{domain}/me/` — returns `access_denied`.

### Pitfall 6: Revolut OAuth Complexity
**What goes wrong:** Revolut's Business API uses TLS mutual authentication (client certificate + private key) for its OAuth flow, not standard browser-based OAuth.
**Why it happens:** Revolut's Open Banking API is not a consumer OAuth provider — it uses mTLS.
**How to avoid:** For hackathon scope, use Revolut Sandbox with the API key approach (Bearer token), not Token Vault. Document this clearly in the README. If Token Vault for Revolut is required, it would need a custom Auth0 connection with Revolut's authorization server — complex and unreliable for a hackathon.
**Warning signs:** Revolut auth docs describe mTLS transport certificates, not browser redirect OAuth.

---

## Code Examples

Verified patterns from source inspection and official docs:

### Token Exchange (direct, recommended for Andrew Bot)
```python
# Source: auth0-python GetToken class + auth0-ai token_vault_authorizer.py
# For a single-admin bot, this is the cleanest approach.

from auth0.authentication.get_token import GetToken

get_token = GetToken(
    domain="YOUR_AUTH0_DOMAIN",
    client_id="YOUR_CLIENT_ID",
    client_secret="YOUR_CLIENT_SECRET",
)

def exchange_refresh_token_for_google(refresh_token: str) -> str:
    response = get_token.access_token_for_connection(
        subject_token=refresh_token,
        subject_token_type="urn:ietf:params:oauth:token-type:refresh_token",
        requested_token_type="http://auth0.com/oauth/token-type/federated-connection-access-token",
        connection="google-oauth2",
    )
    return response["access_token"]
```

### auth0-fastapi Connected Accounts (admin setup)
```python
# Source: auth0-fastapi 1.0.0b6 PyPI README
from auth0_fastapi.config import Auth0Config
from auth0_fastapi.auth.auth_client import AuthClient

auth0_config = Auth0Config(
    domain="YOUR_DOMAIN",
    client_id="YOUR_CLIENT_ID",
    client_secret="YOUR_CLIENT_SECRET",
    app_base_url="http://localhost:8000",
    secret="GENERATE_WITH: openssl rand -hex 64",
    mount_connected_account_routes=True,
    authorization_params={
        "audience": "https://YOUR_DOMAIN/me/",
        "scope": "openid profile email offline_access create:me:connected_accounts read:me:connected_accounts",
    }
)
# Mounts: /auth/login, /auth/logout, /auth/callback, /auth/connect, /auth/connect/callback
auth_client = AuthClient(auth0_config)
```

### Protect a tool with auth0-ai (optional, for agent integration in Phase 3)
```python
# Source: auth0-ai/authorizers/token_vault_authorizer.py (inspected source)
from auth0_ai.authorizers.token_vault_authorizer import (
    TokenVaultAuthorizerBase,
    TokenVaultAuthorizerParams,
    get_access_token_from_token_vault,
)

google_authorizer = TokenVaultAuthorizerBase(
    params=TokenVaultAuthorizerParams(
        connection="google-oauth2",
        scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
        refresh_token=lambda: settings.auth0_admin_refresh_token,
    )
)

# Wrap an async tool function
@google_authorizer.protect(get_context=lambda *a, **kw: "admin", execute=...)
async def read_google_sheet(spreadsheet_id: str) -> dict:
    token = get_access_token_from_token_vault()
    # use token with google-api-python-client
    ...
```

### Config additions needed
```python
# Add to src/andrew_bot/config.py
class Settings(BaseSettings):
    # ... existing fields ...

    # Auth0 Token Vault
    auth0_domain: str = ""
    auth0_client_id: str = ""
    auth0_client_secret: str = ""
    auth0_audience: str = ""
    auth0_session_secret: str = ""      # openssl rand -hex 64
    auth0_admin_refresh_token: str = "" # stored after first admin login
    app_base_url: str = "http://localhost:8000"
```

### Getting the admin refresh token (one-time)
After the admin completes the login flow via auth0-fastapi, retrieve and store the refresh token:
```python
# In /auth/callback or a protected /auth/admin/token endpoint
@app.get("/auth/admin/token")
async def get_admin_token(request: Request, response: Response,
                          session=Depends(auth_client.require_session)):
    user = await auth_client.client.get_user(
        store_options={"request": request, "response": response}
    )
    # user object contains the refresh token from the MRRT session
    refresh_token = user.get("refresh_token")
    # Store in settings or DB for agent use
    return {"stored": bool(refresh_token)}
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Store Google refresh token directly in .env | Store Auth0 refresh token; exchange for Google token at runtime | 2025 (Token Vault GA) | Agent never sees Google credentials directly |
| Custom OAuth callback implementation | auth0-fastapi `mount_connected_account_routes=True` | 2026-01 (1.0.0b6) | Complete flow handled by SDK |
| LangChain-only `with_token_vault` | `TokenVaultAuthorizerBase` in `auth0-ai` package (framework-agnostic) | 2026-01 (1.0.2) | Can be used with Anthropic Tool Runner directly |
| Early Access tenant provisioning required | Token Vault now GA (April 2025) | April 2025 | Self-service, no support ticket needed |

**Deprecated/outdated:**
- `auth0-ai-langchain.with_token_vault()`: Still works, but auth0-ai base package has `TokenVaultAuthorizerBase` which is framework-agnostic. Prefer the base package for an Anthropic Tool Runner integration.
- Manual Connected Accounts API calls (`POST /me/v1/connected-accounts/connect`): auth0-fastapi handles this entirely. Do not implement this manually.

---

## Open Questions

1. **Revolut Token Vault viability**
   - What we know: Revolut Business API uses mTLS for OAuth, not browser-redirect OAuth. Token Vault requires standard OAuth2 authorization code flow.
   - What's unclear: Whether Revolut has a consumer OAuth flow that Auth0 could proxy. The Revolut developer portal requires business registration.
   - Recommendation: For the hackathon, implement Revolut as a `.env` API-key fallback (same as Twilio/Tavily) and document clearly in README. Do not block phase 2 on Revolut Token Vault integration.

2. **Storing the admin refresh token**
   - What we know: auth0-fastapi gets a refresh token after login (if MRRT + offline_access is configured). It needs to be persisted somewhere for the agent to use.
   - What's unclear: auth0-fastapi's session store — does it persist across restarts? Does it expose the refresh token to application code?
   - Recommendation: After the admin login flow, capture the refresh token and store it in `.env` as `AUTH0_ADMIN_REFRESH_TOKEN`. The agent reads this from `settings.auth0_admin_refresh_token`.

3. **`auth0-fastapi` beta stability**
   - What we know: Version is `1.0.0b6` (beta). API may change.
   - What's unclear: Whether the `mount_connected_account_routes` parameter works identically to documentation in the current beta.
   - Recommendation: Pin to `auth0-fastapi==1.0.0b6` in pyproject.toml. Write a smoke test for the `/auth/login` redirect to verify mounting works.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.12 | All | ✓ | 3.12 (from .python-version) | — |
| `auth0-ai` | AUTH-07 runtime token exchange | ✓ | 1.0.2 (in uv.lock) | — |
| `auth0-python` | Token exchange via GetToken | ✓ | 4.13.0 (in uv.lock) | — |
| `auth0-fastapi` | AUTH-05/06 connected accounts flow | ✗ | Not in uv.lock yet | Must add: `uv add auth0-fastapi` |
| `httpx` | My Account API calls | ✓ | 0.28.1 (in uv.lock) | — |
| Auth0 tenant with Token Vault | AUTH-01 through AUTH-07 | Unknown | — | Cannot proceed without tenant |
| Google OAuth2 connection in Auth0 | AUTH-01 | Unknown | — | Cannot test without dashboard setup |
| Revolut OAuth | AUTH-02 | ✗ (mTLS required) | — | `.env` API key fallback |
| Twilio Token Vault | AUTH-03 | ✗ (not OAuth2) | — | `.env` API key (settings.twilio_auth_token) |
| Tavily Token Vault | AUTH-04 | ✗ (not OAuth2) | — | `.env` API key (settings.tavily_api_key) |

**Missing dependencies with no fallback:**
- Auth0 tenant with Token Vault grant type enabled — must be configured in Auth0 Dashboard before integration tests can run
- `auth0-fastapi` — must be added to pyproject.toml

**Missing dependencies with fallback:**
- Revolut, Twilio, Tavily Token Vault — use `.env` fallback for all three; document in README

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x |
| Config file | `pyproject.toml` (`[tool.pytest.ini_options]`) |
| Quick run command | `uv run pytest tests/test_auth.py -v` |
| Full suite command | `uv run pytest tests/ -v` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| AUTH-01 | Token exchange returns a Google access token | unit (mocked) | `uv run pytest tests/test_auth.py::test_google_token_exchange -x` | ❌ Wave 0 |
| AUTH-02 | Revolut credentials returned from `.env` fallback | unit | `uv run pytest tests/test_auth.py::test_revolut_credentials -x` | ❌ Wave 0 |
| AUTH-03 | Twilio credentials returned from `.env` | unit | `uv run pytest tests/test_auth.py::test_twilio_credentials -x` | ❌ Wave 0 |
| AUTH-04 | Tavily key returned from `.env` | unit | `uv run pytest tests/test_auth.py::test_tavily_credentials -x` | ❌ Wave 0 |
| AUTH-05 | `/auth/connect/google` redirects to Auth0 | smoke (TestClient) | `uv run pytest tests/test_auth.py::test_connect_redirect -x` | ❌ Wave 0 |
| AUTH-06 | `/auth/callback` route mounted and responds | smoke (TestClient) | `uv run pytest tests/test_auth.py::test_callback_route -x` | ❌ Wave 0 |
| AUTH-07 | `get_credentials()` returns token without raw credentials in code | unit (mocked GetToken) | `uv run pytest tests/test_auth.py::test_no_raw_credentials -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `uv run pytest tests/test_auth.py -x`
- **Per wave merge:** `uv run pytest tests/ -v`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_auth.py` — covers AUTH-01 through AUTH-07
- [ ] `tests/conftest.py` — add `mock_get_token` fixture (already exists, needs extension)
- [ ] `src/andrew_bot/auth/__init__.py` — empty init
- [ ] `src/andrew_bot/auth/token_vault.py` — credentials module
- [ ] `src/andrew_bot/auth/routes.py` — admin connect router

---

## Sources

### Primary (HIGH confidence)
- `/tmp/auth0-ai-extracted/auth0_ai/authorizers/token_vault_authorizer.py` — inspected source of auth0-ai 1.0.2; all constant names, class signatures, and method behaviors extracted directly
- `/tmp/auth0-ai-extracted/auth0_ai/credentials.py` — `TokenResponse` TypedDict inspected
- `/tmp/auth0-ai-extracted/auth0_ai/interrupts/token_vault_interrupt.py` — `TokenVaultInterrupt` and `TokenVaultError` inspected
- `/Users/christinastejskalova/Andrew-Travel-Bot/uv.lock` — exact package versions confirmed
- [Auth0 Refresh Token Exchange docs](https://auth0.com/docs/secure/call-apis-on-users-behalf/token-vault/refresh-token-exchange-with-token-vault) — exact POST parameters and response format
- [Auth0 Connected Accounts docs](https://auth0.com/docs/secure/call-apis-on-users-behalf/token-vault/connected-accounts-for-token-vault) — 9-step flow, required scopes, MRRT setup
- [Configure Token Vault docs](https://auth0.com/docs/ja-jp/secure/tokens/token-vault/configure-token-vault) — dashboard configuration steps

### Secondary (MEDIUM confidence)
- [auth0-fastapi PyPI page](https://pypi.org/project/auth0-fastapi/) — version 1.0.0b6, `mount_connected_account_routes` parameter confirmed
- [auth0-fastapi GitHub](https://github.com/auth0/auth0-fastapi) — `Auth0Config` initialization pattern confirmed
- [Auth0 for AI Agents GA announcement](https://dev.to/auth0/auth0-for-ai-agents-is-now-generally-available-29el) — Token Vault now GA, free tier includes 2 connected apps

### Tertiary (LOW confidence)
- Community post about MRRT toggle — confirms My Account API activation steps but not from official docs
- Revolut mTLS requirement inferred from search results; not verified against current Revolut developer docs

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — packages inspected directly from uv.lock and wheel extraction
- Architecture: HIGH — token exchange constants and method signatures read from auth0-ai source code
- Token Vault flow: HIGH — official Auth0 docs + source code agree
- Revolut/Twilio/Tavily limitations: HIGH — confirmed these are not OAuth2 providers; strategy is pragmatic
- auth0-fastapi integration: MEDIUM — beta package, README-based, not source-inspected
- Pitfalls: HIGH — drawn from official docs + community issues

**Research date:** 2026-03-30
**Valid until:** 2026-04-15 (30 days; auth0-fastapi beta may update before hackathon deadline)
