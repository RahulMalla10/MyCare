from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator


ChatRole = Literal["user", "assistant"]
VerificationStatus = Literal[
    "not_applicable",
    "verified",
    "verification_failed",
    "urgent_notice",
    "abstained",
]


class ChatMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: int | None = Field(default=None, gt=0)
    content: str = Field(min_length=1, max_length=4000)
    document_ids: list[PositiveInt] | None = Field(default=None, min_length=1)

    @field_validator("document_ids")
    @classmethod
    def require_unique_document_ids(cls, value: list[int] | None) -> list[int] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("Attached document IDs must be unique.")
        return value

    @field_validator("content")
    @classmethod
    def normalize_content(cls, value: str) -> str:
        content = value.strip()
        if not content:
            raise ValueError("Message cannot be empty.")
        return content


class ChatSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class ChatSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    citation_id: str
    source_type: str
    source_date: date | None
    document_id: int | None
    page_no: int | None
    patient_entry_type: str | None
    patient_entry_id: str | None
    label: str
    excerpt: str


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: ChatRole
    content: str
    verification_status: VerificationStatus
    created_at: datetime
    sources: list[ChatSourceResponse] = Field(default_factory=list)


class ChatSessionHistoryResponse(BaseModel):
    session: ChatSessionResponse
    messages: list[ChatMessageResponse]


class ChatTurnResponse(BaseModel):
    session_id: int
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
