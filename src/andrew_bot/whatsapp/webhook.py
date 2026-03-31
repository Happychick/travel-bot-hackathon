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
    from andrew_bot.storage.queries import insert_raw_message

    conn = init_db(settings.db_path)
    try:
        msg_id = insert_raw_message(conn, msg)
        logger.info("Stored message %s (id=%d) from %s", MessageSid, msg_id, From)
    finally:
        conn.close()

    return {"status": "received", "message_id": msg_id}
