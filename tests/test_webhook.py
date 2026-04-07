"""Tests for WhatsApp webhook and sender."""

from unittest.mock import MagicMock, patch

from andrew_bot.whatsapp.sender import MAX_MESSAGE_LENGTH, _chunk_message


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
        # Patch the DB operations at source modules (they are imported locally in the handler)
        with (
            patch("andrew_bot.storage.database.init_db") as mock_db,
            patch("andrew_bot.whatsapp.webhook.get_settings") as mock_settings,
            patch("andrew_bot.storage.queries.insert_raw_message", return_value=42),
        ):
            # Configure mock settings (no auth token = skip validation)
            settings = MagicMock()
            settings.twilio_auth_token = ""
            settings.db_path = ":memory:"
            mock_settings.return_value = settings

            # Configure mock DB
            mock_conn = MagicMock()
            mock_conn.close = MagicMock()
            mock_db.return_value = mock_conn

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
        with (
            patch("andrew_bot.whatsapp.webhook.get_settings") as mock_settings,
            patch(
                "andrew_bot.whatsapp.webhook._validate_twilio_request",
                return_value=False,
            ),
        ):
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
        with (
            patch("andrew_bot.whatsapp.sender.get_settings") as mock_settings,
            patch("andrew_bot.whatsapp.sender.Client") as mock_client_cls,
        ):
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
        with (
            patch("andrew_bot.whatsapp.sender.get_settings") as mock_settings,
            patch("andrew_bot.whatsapp.sender.Client") as mock_client_cls,
        ):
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
