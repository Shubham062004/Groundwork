from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: str
    role: str
    status: str
    email_verified_at: datetime | None
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserResponse


class UpdateProfileRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class SessionInfoResponse(BaseModel):
    id: uuid.UUID
    user_agent: str | None
    last_seen_at: datetime
    expires_at: datetime
    created_at: datetime
    is_current: bool


class CsrfResponse(BaseModel):
    csrf_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


class MessageResponse(BaseModel):
    message: str


class DeleteAccountRequest(BaseModel):
    password: str | None = Field(default=None, min_length=1, max_length=128)


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    entity_type: str
    entity_id: uuid.UUID | None
    created_at: datetime


class UsageByPurposeItem(BaseModel):
    purpose: str
    calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    avg_latency_ms: int


class UserUsageResponse(BaseModel):
    period_start: datetime
    period_end: datetime
    token_limit: int
    tokens_used: int
    tokens_remaining: int | None
    usage_percent: float
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    call_count: int
    by_purpose: list[UsageByPurposeItem]
