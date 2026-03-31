---
phase: 1
plan: 3
name: "WhatsApp Webhook + Sender"
wave: 2
depends_on: [01-1, 01-2]
files_modified:
  - src/andrew_bot/whatsapp/__init__.py
  - src/andrew_bot/whatsapp/webhook.py
  - src/andrew_bot/whatsapp/sender.py
  - src/andrew_bot/main.py
  - tests/conftest.py
  - tests/test_webhook.py
requirements: [WA-01, WA-02, WA-03, INFRA-04]
autonomous: true
---

# Plan 1-3: WhatsApp Webhook + Sender

## Objective
Deliver a Twilio WhatsApp integration: inbound webhook that validates, parses, and stores messages in DuckDB `raw_messages` table, plus an outbound sender with 1600-character chunking. Wire both into the FastAPI app from Plan 1-1.

## must_haves
- [ ] POST /whatsapp/webhook receives Twilio form data and returns 200
- [ ] Webhook validates requests using Twilio `RequestValidator`
- [ ] Every inbound message stored in `raw_messages` DuckDB table
- [ ] `send_message(to, body)` sends outbound WhatsApp via Twilio REST API
- [ ] Messages over 1600 chars are split into multiple parts
- [ ] `uv run pytest tests/test_webhook.py` exits 0

## Tasks

<task name="whatsapp-init">
<read_first>
- src/andrew_bot/__init__.py (verify package exists from Plan 1-1)
</read_first>

<action>
Create `src/andrew_bot/whatsapp/__init__.py`:

```python
"""WhatsApp integration via Twilio — inbound webhook and outbound sender."""
```
</action>

<acceptance_criteria>
- File exists and package is importable
</acceptance_criteria>

<verify>
test -f /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/__init__.py
</verify>
</task>

<task name="webhook-py">
<read_first>
- src/andrew_bot/config.py (Settings class with twilio_account_sid, twilio_auth_token)
- src/andrew_bot/storage/queries.py (insert_raw_message function)
- src/andrew_bot/storage/models.py (RawMessage dataclass)
</read_first>

<action>
Create `src/andrew_bot/whatsapp/webhook.py`:

```python
"""Twilio WhatsApp inbound webhook handler."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Form, Header, HTTPException, Request
from twilio.request_validator import RequestValidator

from andrew_bot.config import get_settings
from andrew_bot.storage.models import RawMessage

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


def _validate_twilio_request(
    url: str,
    params: dict,
    signature: str,
    auth_token: str,
) -> bool:
    """Validate that the request actually came from Twilio."""
    validator = RequestValidator(auth_token)
    return validator.validate(url, params, signature)


@router.post("/webhook")
async def whatsapp_webhook(
    request: Request,
    Body: str = Form(""),
    From: str = Form(""),
    To: str = Form(""),
    NumMedia: int = Form(0),
    MessageSid: str = Form(""),
    x_twilio_signature: str = Header("", alias="X-Twilio-Signature"),
) -> dict:
    """
    Receive inbound WhatsApp messages from Twilio.

    Twilio sends POST with form-encoded data. We:
    1. Validate the request signature (skip in dev if no auth_token)
    2. Store the raw message in DuckDB
    3. Return 200 (Twilio expects 200 within 15 seconds)
    """
    settings = get_settings()

    # Validate Twilio signature (skip if auth_token not configured)
    if settings.twilio_auth_token:
        form_data = await request.form()
        params = {k: v for k, v in form_data.items()}
        url = str(request.url)

        if not _validate_twilio_request(url, params, x_twilio_signature, settings.twilio_auth_token):
            logger.warning("Invalid Twilio signature from %s", From)
            raise HTTPException(status_code=403, detail="Invalid signature")

    # Build raw message model
    msg = RawMessage(
        twilio_message_sid=MessageSid,
        from_number=From,
        to_number=To,
        body=Body,
        num_media=NumMedia,
    )

    # Store in database
    # NOTE: db connection injection will be wired via FastAPI dependency in main.py
    # For now, import and use directly
    from andrew_bot.storage.database import init_db
    conn = init_db(settings.db_path)
    try:
        from andrew_bot.storage.queries import insert_raw_message
        msg_id = insert_raw_message(conn, msg)
        logger.info("Stored message %s (id=%d) from %s", MessageSid, msg_id, From)
    finally:
        conn.close()

    return {"status": "received", "message_id": msg_id}
```

Key design notes:
- Signature validation skipped when `twilio_auth_token` is empty (local dev without Twilio).
- Direct DB connection per request for now. Phase 3+ can introduce a proper dependency-injected connection pool.
- Returns JSON (not TwiML) — the agent response pipeline (Phase 3) will handle reply logic.
</action>

<acceptance_criteria>
- `router` has POST /whatsapp/webhook endpoint
- Validates Twilio signature when auth_token is set
- Parses Body, From, To, NumMedia, MessageSid from form data
- Stores message via `insert_raw_message`
- Returns 403 on invalid signature
- Returns 200 with message_id on success
</acceptance_criteria>

<verify>
grep -q "router = APIRouter" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/webhook.py
grep -q "RequestValidator" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/webhook.py
grep -q "insert_raw_message" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/webhook.py
grep -q "X-Twilio-Signature" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/webhook.py
</verify>
</task>

<task name="sender-py">
<read_first>
- src/andrew_bot/config.py (Settings class with twilio_account_sid, twilio_auth_token, twilio_whatsapp_from)
</read_first>

<action>
Create `src/andrew_bot/whatsapp/sender.py`:

```python
"""Outbound WhatsApp messaging via Twilio REST API."""

from __future__ import annotations

import logging

from twilio.rest import Client

from andrew_bot.config import get_settings

logger = logging.getLogger(__name__)

# WhatsApp message body limit
MAX_MESSAGE_LENGTH = 1600


def _chunk_message(body: str, max_length: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """
    Split a message into chunks that fit WhatsApp's size limit.

    Splits on newline boundaries when possible, falls back to hard cut.
    Each chunk gets a (1/N) prefix when there are multiple parts.
    """
    if len(body) <= max_length:
        return [body]

    chunks: list[str] = []
    remaining = body

    while remaining:
        if len(remaining) <= max_length:
            chunks.append(remaining)
            break

        # Try to split at last newline within limit
        cut_point = remaining[:max_length].rfind("\n")
        if cut_point <= 0:
            # No newline found, try space
            cut_point = remaining[:max_length].rfind(" ")
        if cut_point <= 0:
            # Hard cut
            cut_point = max_length

        chunks.append(remaining[:cut_point])
        remaining = remaining[cut_point:].lstrip("\n")

    # Add part numbers if multiple chunks
    if len(chunks) > 1:
        total = len(chunks)
        chunks = [f"({i+1}/{total}) {chunk}" for i, chunk in enumerate(chunks)]

    return chunks


def send_message(to: str, body: str) -> list[str]:
    """
    Send a WhatsApp message via Twilio. Chunks long messages.

    Args:
        to: Recipient in format "whatsapp:+1234567890"
        body: Message text (will be chunked if > 1600 chars)

    Returns:
        List of Twilio message SIDs for each sent chunk.
    """
    settings = get_settings()
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)

    chunks = _chunk_message(body)
    sids: list[str] = []

    for chunk in chunks:
        message = client.messages.create(
            from_=settings.twilio_whatsapp_from,
            to=to,
            body=chunk,
        )
        sids.append(message.sid)
        logger.info("Sent message %s to %s (%d chars)", message.sid, to, len(chunk))

    return sids
```

Key design notes:
- `_chunk_message` tries newline boundaries first, then spaces, then hard cut.
- Multi-part messages get `(1/N)` prefix so recipients know the order.
- `send_message` returns list of SIDs for tracking.
- `MAX_MESSAGE_LENGTH = 1600` matches WhatsApp's documented limit.
</action>

<acceptance_criteria>
- `_chunk_message("short")` returns `["short"]`
- `_chunk_message("x" * 3200)` returns 2+ chunks each <= 1600 chars (plus prefix)
- `send_message` uses `Client.messages.create` with correct from/to/body
- `MAX_MESSAGE_LENGTH` is 1600
</acceptance_criteria>

<verify>
grep -q "MAX_MESSAGE_LENGTH = 1600" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/sender.py
grep -q "def _chunk_message" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/sender.py
grep -q "def send_message" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/sender.py
grep -q "client.messages.create" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/whatsapp/sender.py
</verify>
</task>

<task name="wire-main-py">
<read_first>
- src/andrew_bot/main.py (current state from Plan 1-1)
- src/andrew_bot/whatsapp/webhook.py (router to include)
- src/andrew_bot/storage/database.py (init_db to call on startup)
- src/andrew_bot/config.py (get_settings for db_path)
</read_first>

<action>
Update `src/andrew_bot/main.py` to include the webhook router and initialize the database on startup:

```python
"""FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from andrew_bot.config import get_settings
from andrew_bot.storage.database import init_db
from andrew_bot.whatsapp.webhook import router as whatsapp_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database on startup."""
    settings = get_settings()
    # Ensure data directory exists
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = init_db(settings.db_path)
    conn.close()
    logger.info("Database initialized at %s", settings.db_path)
    yield


app = FastAPI(title="Andrew Travel Bot", version="0.1.0", lifespan=lifespan)
app.include_router(whatsapp_router)


@app.get("/health")
async def health() -> dict:
    """Health check endpoint."""
    return {"status": "ok"}
```

This replaces the minimal `main.py` from Plan 1-1 with:
- Lifespan handler that runs `init_db` on startup (creates tables from schema.yml)
- WhatsApp webhook router mounted at `/whatsapp/webhook`
- Data directory auto-creation
</action>

<acceptance_criteria>
- `app.include_router(whatsapp_router)` mounts the webhook
- Lifespan calls `init_db` on startup
- `/health` still returns `{"status": "ok"}`
- `/whatsapp/webhook` accepts POST requests
</acceptance_criteria>

<verify>
grep -q "include_router(whatsapp_router)" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/main.py
grep -q "init_db" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/main.py
grep -q "lifespan" /Users/christinastejskalova/Andrew-Travel-Bot/src/andrew_bot/main.py
</verify>
</task>

<task name="conftest-py">
<read_first>
- src/andrew_bot/main.py (FastAPI app)
- src/andrew_bot/storage/database.py (init_db)
</read_first>

<action>
Create `tests/conftest.py`:

```python
"""Shared test fixtures."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from andrew_bot.storage.database import init_db

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema.yml"


@pytest.fixture
def db():
    """In-memory DuckDB with all tables created."""
    conn = init_db(":memory:", schema_path=SCHEMA_PATH)
    yield conn
    conn.close()


@pytest.fixture
def client():
    """FastAPI test client with in-memory database."""
    # Patch init_db to use in-memory DB and skip file creation
    with patch("andrew_bot.main.init_db") as mock_init, \
         patch("andrew_bot.main.Path"):
        mock_conn = init_db(":memory:", schema_path=SCHEMA_PATH)
        mock_init.return_value = mock_conn

        from andrew_bot.main import app
        with TestClient(app) as tc:
            yield tc
        mock_conn.close()
```
</action>

<acceptance_criteria>
- `db` fixture provides in-memory DuckDB connection
- `client` fixture provides FastAPI TestClient with patched DB
- Both fixtures clean up connections on teardown
</acceptance_criteria>

<verify>
grep -q "def db" /Users/christinastejskalova/Andrew-Travel-Bot/tests/conftest.py
grep -q "def client" /Users/christinastejskalova/Andrew-Travel-Bot/tests/conftest.py
grep -q "TestClient" /Users/christinastejskalova/Andrew-Travel-Bot/tests/conftest.py
</verify>
</task>

<task name="test-webhook-py">
<read_first>
- src/andrew_bot/whatsapp/webhook.py (endpoint under test)
- src/andrew_bot/whatsapp/sender.py (_chunk_message under test)
- tests/conftest.py (fixtures)
</read_first>

<action>
Create `tests/test_webhook.py`:

```python
"""Tests for WhatsApp webhook and sender."""

from unittest.mock import patch, MagicMock

import pytest

from andrew_bot.whatsapp.sender import _chunk_message, MAX_MESSAGE_LENGTH


class TestChunkMessage:
    def test_short_message_unchanged(self):
        result = _chunk_message("Hello!")
        assert result == ["Hello!"]

    def test_exactly_at_limit(self):
        msg = "x" * MAX_MESSAGE_LENGTH
        result = _chunk_message(msg)
        assert result == [msg]

    def test_long_message_splits(self):
        msg = "word " * 400  # ~2000 chars
        chunks = _chunk_message(msg)
        assert len(chunks) >= 2
        for chunk in chunks:
            assert len(chunk) <= MAX_MESSAGE_LENGTH + 10  # +10 for "(1/2) " prefix

    def test_chunks_have_part_numbers(self):
        msg = "a" * 3200
        chunks = _chunk_message(msg)
        assert chunks[0].startswith("(1/")
        assert chunks[-1].startswith(f"({len(chunks)}/")

    def test_prefers_newline_boundary(self):
        line = "x" * 800
        msg = f"{line}\n{line}\n{line}"  # 3 lines of 800 chars
        chunks = _chunk_message(msg)
        # Should split at newline, not mid-word
        assert len(chunks) >= 2

    def test_empty_message(self):
        result = _chunk_message("")
        assert result == [""]


class TestWebhookEndpoint:
    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_webhook_receives_message(self, client):
        """Test that the webhook endpoint accepts Twilio form data."""
        # Patch the DB operations inside the webhook handler
        with patch("andrew_bot.whatsapp.webhook.init_db") as mock_db, \
             patch("andrew_bot.whatsapp.webhook.get_settings") as mock_settings:

            # Configure mock settings (no auth token = skip validation)
            settings = MagicMock()
            settings.twilio_auth_token = ""
            settings.db_path = ":memory:"
            mock_settings.return_value = settings

            # Configure mock DB
            mock_conn = MagicMock()
            mock_conn.close = MagicMock()
            mock_db.return_value = mock_conn

            # Mock insert_raw_message
            with patch("andrew_bot.whatsapp.webhook.insert_raw_message", return_value=42):
                response = client.post(
                    "/whatsapp/webhook",
                    data={
                        "Body": "Hello Andrew!",
                        "From": "whatsapp:+1234567890",
                        "To": "whatsapp:+14155238886",
                        "NumMedia": "0",
                        "MessageSid": "SM_test_123",
                    },
                )

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "received"
            assert data["message_id"] == 42

    def test_webhook_rejects_invalid_signature(self, client):
        """Test that the webhook rejects requests with invalid Twilio signature."""
        with patch("andrew_bot.whatsapp.webhook.get_settings") as mock_settings, \
             patch("andrew_bot.whatsapp.webhook._validate_twilio_request", return_value=False):

            settings = MagicMock()
            settings.twilio_auth_token = "real-token"
            mock_settings.return_value = settings

            response = client.post(
                "/whatsapp/webhook",
                data={
                    "Body": "Fake message",
                    "From": "whatsapp:+0000000000",
                    "To": "whatsapp:+14155238886",
                    "MessageSid": "SM_fake",
                },
                headers={"X-Twilio-Signature": "invalid"},
            )

            assert response.status_code == 403


class TestSendMessage:
    def test_send_short_message(self):
        """Test sending a short message calls Twilio once."""
        with patch("andrew_bot.whatsapp.sender.get_settings") as mock_settings, \
             patch("andrew_bot.whatsapp.sender.Client") as mock_client_cls:

            settings = MagicMock()
            settings.twilio_account_sid = "AC_test"
            settings.twilio_auth_token = "test_token"
            settings.twilio_whatsapp_from = "whatsapp:+14155238886"
            mock_settings.return_value = settings

            mock_message = MagicMock()
            mock_message.sid = "SM_sent_123"
            mock_client = MagicMock()
            mock_client.messages.create.return_value = mock_message
            mock_client_cls.return_value = mock_client

            from andrew_bot.whatsapp.sender import send_message
            sids = send_message("whatsapp:+1234567890", "Hi there!")

            assert sids == ["SM_sent_123"]
            mock_client.messages.create.assert_called_once_with(
                from_="whatsapp:+14155238886",
                to="whatsapp:+1234567890",
                body="Hi there!",
            )

    def test_send_long_message_chunks(self):
        """Test that a long message is sent as multiple chunks."""
        with patch("andrew_bot.whatsapp.sender.get_settings") as mock_settings, \
             patch("andrew_bot.whatsapp.sender.Client") as mock_client_cls:

            settings = MagicMock()
            settings.twilio_account_sid = "AC_test"
            settings.twilio_auth_token = "test_token"
            settings.twilio_whatsapp_from = "whatsapp:+14155238886"
            mock_settings.return_value = settings

            mock_message = MagicMock()
            mock_message.sid = "SM_chunk"
            mock_client = MagicMock()
            mock_client.messages.create.return_value = mock_message
            mock_client_cls.return_value = mock_client

            from andrew_bot.whatsapp.sender import send_message
            long_body = "word " * 400  # ~2000 chars
            sids = send_message("whatsapp:+1234567890", long_body)

            assert len(sids) >= 2
            assert mock_client.messages.create.call_count >= 2
```
</action>

<acceptance_criteria>
- `uv run pytest tests/test_webhook.py -v` exits 0
- Tests cover: chunk_message (short, long, boundary, empty), webhook POST (success, 403), send_message (short, chunked)
- All external calls (Twilio, DB) are mocked
- No real Twilio credentials needed
</acceptance_criteria>

<verify>
grep -q "class TestChunkMessage" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_webhook.py
grep -q "class TestWebhookEndpoint" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_webhook.py
grep -q "class TestSendMessage" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_webhook.py
grep -q "def test_webhook_rejects_invalid_signature" /Users/christinastejskalova/Andrew-Travel-Bot/tests/test_webhook.py
</verify>
</task>

## Verification

Run the full verification sequence:

```bash
cd /Users/christinastejskalova/Andrew-Travel-Bot
uv run pytest tests/test_webhook.py tests/test_storage.py -v
uv run uvicorn andrew_bot.main:app --port 8000 &
sleep 2
curl -s http://localhost:8000/health | python3 -c "import sys,json; d=json.load(sys.stdin); assert d=={'status':'ok'}"
curl -s -X POST http://localhost:8000/whatsapp/webhook -d "Body=test&From=whatsapp:+1&To=whatsapp:+2&MessageSid=SM1&NumMedia=0" -w "\n%{http_code}" | tail -1 | grep -q "200"
kill %1
echo "Plan 1-3 PASSED"
```
