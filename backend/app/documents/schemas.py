from datetime import date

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
