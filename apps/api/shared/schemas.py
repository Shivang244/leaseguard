"""Shared Pydantic domain schemas for LeaseGuard API, Step Functions, and EC2 OCR Worker."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class DocumentType(StrEnum):
    LEASE = "lease"
    OFFER_LETTER = "offer_letter"
    CONTRACT_NDA = "contract_nda"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    EXTRACTING = "EXTRACTING"
    ANALYZING = "ANALYZING"
    READY = "READY"
    FAILED = "FAILED"


class RiskSeverity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class BoundingBox(BaseModel):
    """Normalized [x0, y0, x1, y1] coordinates in 0..1 relative to page width/height."""

    x0: float
    y0: float
    x1: float
    y1: float


class ExtractedBlock(BaseModel):
    block_id: str
    page: int  # 1-indexed
    text: str
    bbox: BoundingBox


class ExtractedDocument(BaseModel):
    review_id: str
    page_count: int
    engine: str
    blocks: list[ExtractedBlock] = Field(default_factory=list)


class ClauseFlag(BaseModel):
    id: str
    category: str
    title: str
    severity: RiskSeverity
    page: int
    bbox: BoundingBox
    excerpt: str
    explanation: str
    suggested_rewrite: str


class ReviewRecord(BaseModel):
    review_id: str
    owner_id: str = "guest"
    filename: str
    doc_type: DocumentType = DocumentType.LEASE
    status: ReviewStatus = ReviewStatus.PENDING
    s3_key: str
    extracted_key: str | None = None
    page_count: int = 0
    risk_score: int = 0  # 0 (safe) .. 100 (high risk)
    summary: str = ""
    llm_provider: str = ""
    ocr_engine: str = ""
    flags: list[ClauseFlag] = Field(default_factory=list)
    error_message: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    expires_at_epoch: int = 0
    pdf_url: str | None = None
