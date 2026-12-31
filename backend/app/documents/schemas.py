from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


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
