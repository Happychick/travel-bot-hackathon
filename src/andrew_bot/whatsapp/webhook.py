"""Twilio WhatsApp inbound webhook handler."""

from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Form, Header, HTTPException, Request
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


async def _process_message(body: str, from_number: str, db_path: str) -> None:
    """Process message through the agent and send response (background task).

    Runs in background so the webhook returns 200 within Twilio's 15s timeout.
    Full pipeline: find conversation → detect phase trigger → load context → agent → respond.
    """
    from andrew_bot.agent.core import run_agent
    from andrew_bot.agent.flows import (
        advance_phase,
        detect_phase_trigger,
        find_or_create_conversation,
        get_trip_context,
    )
    from andrew_bot.storage.database import init_db
    from andrew_bot.tools.executor import ToolExecutor
    from andrew_bot.whatsapp.sender import send_message

    conn = init_db(db_path)
    try:
        # 1. Find or create conversation, auto-register participant
        conversation_id = find_or_create_conversation(conn, from_number)

        # 2. Load trip context for the agent
        context = get_trip_context(conn, conversation_id)

        # 3. Detect if this message should trigger a phase transition
        trigger = detect_phase_trigger(body, context.get("trip_phase", "idle"))
        if trigger:
            success, msg = advance_phase(conn, conversation_id, trigger)
            if success:
                context = get_trip_context(conn, conversation_id)  # reload
                logger.info("Phase advanced to %s", trigger.value)

        # 4. Build tool executor with conversation context
        executor = ToolExecutor(conn=conn, conversation_id=conversation_id)

        # 5. Run the agent with full context
        response_text = await run_agent(
            user_message=body,
            from_number=from_number,
            context=context,
            tool_executor=executor,
        )

        # 6. Send response back via WhatsApp
        if response_text:
            send_message(to=from_number, body=response_text)

    except Exception:
        logger.exception("Failed to process message from %s", from_number)
        try:
            send_message(
                to=from_number,
                body="Something went wrong on my end. Give me a sec and try again.",
            )
        except Exception:
            logger.exception("Failed to send error message")
    finally:
        conn.close()


@router.post("/webhook")
async def whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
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
    3. Kick off agent processing in background
    4. Return 200 immediately (Twilio expects 200 within 15 seconds)
    """
    settings = get_settings()

    # Validate Twilio signature (skip if auth_token not configured)
    if settings.twilio_auth_token:
        form_data = await request.form()
        params = {k: v for k, v in form_data.items()}
        url = str(request.url)

        if not _validate_twilio_request(
            url, params, x_twilio_signature, settings.twilio_auth_token
        ):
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
    from andrew_bot.storage.database import init_db
    from andrew_bot.storage.queries import insert_raw_message

    conn = init_db(settings.db_path)
    try:
        msg_id = insert_raw_message(conn, msg)
        logger.info("Stored message %s (id=%d) from %s", MessageSid, msg_id, From)
    finally:
        conn.close()

    # Process through agent in background (don't block Twilio's 15s timeout)
    if Body.strip():
        background_tasks.add_task(_process_message, Body, From, settings.db_path)

    return {"status": "received", "message_id": msg_id}
