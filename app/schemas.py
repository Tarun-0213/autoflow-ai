"""Pydantic v2 request and response schemas for AutoFlow AI."""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class JobDescriptionCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    department: str = "Engineering"
    description: str = Field(..., min_length=10)
    required_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    min_experience_years: float = 0.0


class JobDescriptionRead(JobDescriptionCreate):
    id: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class EmailIngestPayload(BaseModel):
    """Payload received from n8n Gmail Trigger or Gmail polling agent."""

    sender_email: str
    sender_name: str | None = None
    subject: str
    body: str = ""
    message_id: str | None = None
    job_id: int | None = None
    applied_role: str | None = None
    attachment_filename: str | None = None
    attachment_base64: str | None = None


class EmailDraftRead(BaseModel):
    id: int
    application_id: int
    draft_type: str
    recipient_email: str
    subject: str
    body: str
    status: str
    recruiter_approved: bool
    approved_by: str | None = None
    approved_at: datetime | None = None
    sent_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DraftApprovalRequest(BaseModel):
    approved: bool = True
    recruiter_name: str = Field(..., min_length=2, max_length=120)
    edited_subject: str | None = None
    edited_body: str | None = None


class RecruiterReviewRequest(BaseModel):
    recruiter_review_status: str = Field(
        ...,
        pattern="^(pending_review|shortlisted|interview_scheduled|hold|rejected_by_human)$",
    )
    recruiter_name: str = Field(..., min_length=2, max_length=120)
    recruiter_notes: str | None = None


class CandidateRead(BaseModel):
    id: int
    full_name: str
    email: str
    phone: str | None = None
    education: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    experience_years: float = 0.0
    projects: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    detected_language: str = "en"

    model_config = {"from_attributes": True}


class ApplicationSummary(BaseModel):
    id: int
    candidate_id: int
    candidate_name: str
    candidate_email: str
    job_id: int
    job_title: str
    match_score: float
    category: str
    application_status: str
    recruiter_review_status: str
    is_duplicate: bool
    security_flags: list[str]
    missing_fields: list[str]
    applied_at: datetime


class ApplicationDetail(BaseModel):
    id: int
    candidate: CandidateRead
    job: JobDescriptionRead
    source_channel: str
    email_subject: str | None = None
    resume_filename: str
    extracted_json: dict[str, Any]
    missing_fields: list[str]
    match_score: float
    semantic_score: float
    skill_coverage_score: float
    experience_score: float
    matched_skills: list[str]
    missing_skills: list[str]
    match_explanation: dict[str, Any]
    category: str
    application_status: str
    recruiter_review_status: str
    recruiter_notes: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    is_duplicate: bool
    duplicate_of_id: int | None = None
    security_flags: list[str]
    applied_at: datetime
    email_drafts: list[EmailDraftRead] = Field(default_factory=list)


class AnalyticsSummary(BaseModel):
    total_applications: int
    category_counts: dict[str, int]
    review_status_counts: dict[str, int]
    pending_email_approvals: int
    duplicate_count: int
    security_flagged_count: int
    average_match_score: float


class AuditLogRead(BaseModel):
    id: int
    application_id: int | None
    actor: str
    action: str
    details: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}
