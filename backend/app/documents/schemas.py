from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator


class ReviewedFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=40)
    category: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1)
    unit: str = Field(max_length=80)
    event_date: date | None
    document: str = Field(min_length=1, max_length=255)
    page: int = Field(ge=1)
    snippet: str = Field(min_length=1)
    statement_type: str = Field(min_length=1, max_length=80)
    source_type: str = Field(min_length=1, max_length=40)
    review_status: str = Field(min_length=1, max_length=40)


class DocumentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    category: str
    document_date: date | None
    original_filename: str
    mime_type: str
    extraction_status: str
    extraction_error: str | None
    page_count: int
    created_at: datetime
    reviewed_fact_count: int = 0


class DocumentUploadResponse(DocumentListItem):
    already_present: bool


class DocumentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=80)
    document_date: date | None

    @field_validator("title", "category")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be empty.")
        return normalized


class DocumentBulkDelete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_ids: list[PositiveInt] = Field(min_length=1)

    @field_validator("document_ids")
    @classmethod
    def require_unique_ids(cls, value: list[int]) -> list[int]:
        if len(value) != len(set(value)):
            raise ValueError("Document IDs must be unique.")
        return value


class DocumentPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_no: int
    text: str


class DocumentFactResponse(BaseModel):
    fact_id: str
    category: str
    label: str
    value: str
    unit: str
    event_date: date | None
    page_no: int
    snippet: str
    statement_type: str
    source_type: str
    review_status: str


class DocumentDetailResponse(DocumentListItem):
    pages: list[DocumentPageResponse]
    facts: list[DocumentFactResponse]
    summary_available: bool
