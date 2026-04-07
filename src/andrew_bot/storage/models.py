"""Dataclass models corresponding to DuckDB tables."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class ChatMessage:
    conversation_id: int
    sender_name: str
    role: str  # 'user' or 'assistant'
    body: str
    platform: str = "telegram"
    created_at: datetime | None = None
    id: int | None = None


@dataclass
class RawMessage:
    twilio_message_sid: str
    from_number: str
    to_number: str
    body: str | None = None
    num_media: int = 0
    received_at: datetime | None = None
    processed: bool = False
    id: int | None = None


@dataclass
class Conversation:
    trip_name: str
    phase: str = "idle"
    summary: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None
    id: int | None = None


@dataclass
class Participant:
    conversation_id: int
    whatsapp_number: str
    display_name: str | None = None
    learned_preferences_json: str = "{}"
    joined_at: datetime | None = None
    id: int | None = None


@dataclass
class SurveyResponse:
    conversation_id: int
    participant_id: int
    budget_min: float | None = None
    budget_max: float | None = None
    location_pref: str | None = None
    activity_level: str | None = None
    available_dates: str | None = None
    dietary_needs: str | None = None
    raw_json: str | None = None
    submitted_at: datetime | None = None
    id: int | None = None


@dataclass
class TripOption:
    conversation_id: int
    option_number: int
    title: str
    description: str | None = None
    airbnb_url: str | None = None
    price_per_night: float | None = None
    total_price: float | None = None
    currency: str = "EUR"
    created_at: datetime | None = None
    id: int | None = None


@dataclass
class Vote:
    conversation_id: int
    participant_id: int
    option_id: int
    voted_at: datetime | None = None
    id: int | None = None


@dataclass
class Budget:
    conversation_id: int
    total_budget: float
    currency: str = "EUR"
    updated_at: datetime | None = None
    id: int | None = None


@dataclass
class Transaction:
    conversation_id: int
    participant_id: int
    amount: float
    currency: str = "EUR"
    description: str | None = None
    category: str | None = None
    paid_at: datetime | None = None
    id: int | None = None
