from typing import Any, Literal
from pydantic import BaseModel, Field, ConfigDict


class BaseRequest(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )


class SearchRequest(BaseRequest):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=10, ge=1, le=100)


class SearchResponse(BaseModel):
    query: str
    results: list[Any]
    count: int


class QueryRequest(BaseRequest):
    query: str = Field(min_length=1, max_length=1000)


class TextRequest(BaseRequest):
    text: str = Field(min_length=1, max_length=20000)


class SummaryRequest(TextRequest):

    max_sentences: int = Field(default=2, ge=1, le=10)

    summary_type: Literal["structured", "extractive"] = (
        "structured"
    )


class ComplianceRequest(TextRequest):
    pass


class BatchComplianceRequest(BaseRequest):
    listings: list[ComplianceRequest] = Field(
        min_length=1,
        max_length=50
    )