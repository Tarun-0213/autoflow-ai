"""FastAPI REST endpoints for AutoFlow AI."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app import models, schemas
from app.agents.communicator import CommunicationAgent
from app.agents.email_monitor import EmailMonitoringAgent
from app.agents.orchestrator import RecruitmentOrchestrator
from app.config import get_settings
from app.database import get_db
from app.security import AttachmentValidationError


router = APIRouter(prefix="/api/v1", tags=["AutoFlow AI"])
orchestrator = RecruitmentOrchestrator()
email_monitor = EmailMonitoringAgent()
comm_agent = CommunicationAgent()


def _to_application_summary(app_obj: models.Application) -> schemas.ApplicationSummary:
    return schemas.ApplicationSummary(
        id=app_obj.id,
        candidate_id=app_obj.candidate_id,
        candidate_name=app_obj.candidate.full_name,
        candidate_email=app_obj.candidate.email,
        job_id=app_obj.job_id,
        job_title=app_obj.job.title,
        match_score=app_obj.match_score,
        category=app_obj.category,
        application_status=app_obj.application_status,
        recruiter_review_status=app_obj.recruiter_review_status,
        is_duplicate=app_obj.is_duplicate,
        security_flags=app_obj.security_flags or [],
        missing_fields=app_obj.missing_fields or [],
        applied_at=app_obj.applied_at,
    )


# ---------------------------------------------------------------------------
# Job Descriptions (Multi-JD Support)
# ---------------------------------------------------------------------------

@router.post("/jobs", response_model=schemas.JobDescriptionRead, status_code=status.HTTP_201_CREATED)
def create_job(payload: schemas.JobDescriptionCreate, db: Session = Depends(get_db)):
    job = models.JobDescription(**payload.model_dump())
    db.add(job)
    db.commit()
    db.refresh(job)
    orchestrator.log_event(
        db, actor="recruiter", action="job_created", details={"job_id": job.id, "title": job.title}
    )
    db.commit()
    return job


@router.get("/jobs", response_model=list[schemas.JobDescriptionRead])
def list_jobs(active_only: bool = False, db: Session = Depends(get_db)):
    query = db.query(models.JobDescription)
    if active_only:
        query = query.filter(models.JobDescription.is_active.is_(True))
    return query.order_by(models.JobDescription.id.asc()).all()


# ---------------------------------------------------------------------------
# Application Ingestion (n8n Webhook + Direct Resume Upload + Gmail Poll)
# ---------------------------------------------------------------------------

@router.post("/ingest/email", response_model=schemas.ApplicationDetail, status_code=status.HTTP_201_CREATED)
def ingest_email_webhook(
    payload: schemas.EmailIngestPayload,
    x_webhook_secret: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Webhook endpoint for n8n Gmail Trigger (or simulated email ingestion)."""
    settings = get_settings()
    if (
        settings.n8n_webhook_secret
        and settings.n8n_webhook_secret != "change-me-in-production"
        and x_webhook_secret != settings.n8n_webhook_secret
    ):
        raise HTTPException(status_code=401, detail="Invalid n8n webhook secret.")

    available_roles = [j.title for j in db.query(models.JobDescription).all()]
    parsed_email = email_monitor.parse_webhook_payload(
        sender_email=payload.sender_email,
        sender_name=payload.sender_name,
        subject=payload.subject,
        body=payload.body,
        message_id=payload.message_id,
        applied_role=payload.applied_role,
        attachment_filename=payload.attachment_filename,
        attachment_base64=payload.attachment_base64,
        available_roles=available_roles,
    )

    if not parsed_email.attachment_bytes or not parsed_email.attachment_filename:
        raise HTTPException(
            status_code=400,
            detail="Incoming email must include a base64-encoded PDF/DOCX/TXT resume attachment.",
        )

    try:
        application = orchestrator.process_application(
            db=db,
            filename=parsed_email.attachment_filename,
            file_bytes=parsed_email.attachment_bytes,
            job_id=payload.job_id,
            applied_role=parsed_email.identified_role,
            source_channel="n8n_gmail",
            source_message_id=parsed_email.message_id,
            sender_email=parsed_email.sender_email,
            sender_name=parsed_email.sender_name,
            email_subject=parsed_email.subject,
            email_body=parsed_email.body,
            pre_security_flags=parsed_email.security_flags,
        )
    except AttachmentValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return get_application_detail(application.id, db)


@router.post("/applications/upload", response_model=schemas.ApplicationDetail, status_code=status.HTTP_201_CREATED)
async def upload_application(
    file: UploadFile = File(...),
    job_id: Optional[int] = Form(default=None),
    applied_role: Optional[str] = Form(default=None),
    sender_email: Optional[str] = Form(default=None),
    sender_name: Optional[str] = Form(default=None),
    email_subject: Optional[str] = Form(default="Direct Resume Upload"),
    db: Session = Depends(get_db),
):
    """Upload a PDF/DOCX/TXT resume directly and run the full agentic pipeline."""
    content = await file.read()
    try:
        application = orchestrator.process_application(
            db=db,
            filename=file.filename or "resume.pdf",
            file_bytes=content,
            job_id=job_id,
            applied_role=applied_role,
            source_channel="dashboard_upload",
            sender_email=sender_email,
            sender_name=sender_name,
            email_subject=email_subject,
        )
    except AttachmentValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return get_application_detail(application.id, db)


# ---------------------------------------------------------------------------
# Applications Query, Resume Download, & Analytics
# ---------------------------------------------------------------------------

@router.get("/applications", response_model=list[schemas.ApplicationSummary])
def list_applications(
    category: Optional[str] = None,
    job_id: Optional[int] = None,
    review_status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = (
        db.query(models.Application)
        .options(joinedload(models.Application.candidate), joinedload(models.Application.job))
    )
    if category:
        query = query.filter(models.Application.category == category)
    if job_id:
        query = query.filter(models.Application.job_id == job_id)
    if review_status:
        query = query.filter(models.Application.recruiter_review_status == review_status)

    apps = query.order_by(models.Application.applied_at.desc()).all()
    return [_to_application_summary(a) for a in apps]


@router.get("/applications/{application_id}", response_model=schemas.ApplicationDetail)
def get_application_detail(application_id: int, db: Session = Depends(get_db)):
    app_obj = (
        db.query(models.Application)
        .options(
            joinedload(models.Application.candidate),
            joinedload(models.Application.job),
            joinedload(models.Application.email_drafts),
        )
        .filter(models.Application.id == application_id)
        .first()
    )
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    return app_obj


@router.get("/applications/{application_id}/resume")
def download_resume(application_id: int, db: Session = Depends(get_db)):
    app_obj = db.query(models.Application).filter(models.Application.id == application_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")
    path = Path(app_obj.resume_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored resume file not found on disk.")
    return FileResponse(path=str(path), filename=app_obj.resume_filename)


@router.get("/analytics", response_model=schemas.AnalyticsSummary)
def get_analytics(db: Session = Depends(get_db)):
    total = db.query(func.count(models.Application.id)).scalar() or 0
    avg_score = db.query(func.avg(models.Application.match_score)).scalar() or 0.0

    cat_rows = (
        db.query(models.Application.category, func.count(models.Application.id))
        .group_by(models.Application.category)
        .all()
    )
    category_counts = {cat: count for cat, count in cat_rows}

    rev_rows = (
        db.query(models.Application.recruiter_review_status, func.count(models.Application.id))
        .group_by(models.Application.recruiter_review_status)
        .all()
    )
    review_counts = {st: count for st, count in rev_rows}

    pending_approvals = (
        db.query(func.count(models.EmailDraft.id))
        .filter(models.EmailDraft.status == "pending_approval")
        .scalar()
        or 0
    )
    dup_count = (
        db.query(func.count(models.Application.id))
        .filter(models.Application.is_duplicate.is_(True))
        .scalar()
        or 0
    )
    sec_count = sum(
        1 for a in db.query(models.Application.security_flags).all() if a[0]
    )

    return schemas.AnalyticsSummary(
        total_applications=total,
        category_counts=category_counts,
        review_status_counts=review_counts,
        pending_email_approvals=pending_approvals,
        duplicate_count=dup_count,
        security_flagged_count=sec_count,
        average_match_score=round(float(avg_score), 2),
    )


# ---------------------------------------------------------------------------
# Human-in-the-Loop Recruiter Review & Email Approval/Dispatch
# ---------------------------------------------------------------------------

@router.post("/applications/{application_id}/review", response_model=schemas.ApplicationDetail)
def submit_recruiter_review(
    application_id: int,
    payload: schemas.RecruiterReviewRequest,
    db: Session = Depends(get_db),
):
    app_obj = db.query(models.Application).filter(models.Application.id == application_id).first()
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found.")

    app_obj.recruiter_review_status = payload.recruiter_review_status
    app_obj.recruiter_notes = payload.recruiter_notes
    app_obj.reviewed_by = payload.recruiter_name
    app_obj.reviewed_at = datetime.now(timezone.utc)

    orchestrator.log_event(
        db,
        actor=payload.recruiter_name,
        action="recruiter_review_updated",
        application_id=application_id,
        details={
            "recruiter_review_status": payload.recruiter_review_status,
            "has_notes": bool(payload.recruiter_notes),
        },
    )
    db.commit()
    return get_application_detail(application_id, db)


@router.post("/drafts/{draft_id}/approve", response_model=schemas.EmailDraftRead)
def approve_or_reject_draft(
    draft_id: int,
    payload: schemas.DraftApprovalRequest,
    db: Session = Depends(get_db),
):
    draft = db.query(models.EmailDraft).filter(models.EmailDraft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found.")

    if payload.edited_subject:
        draft.subject = payload.edited_subject
    if payload.edited_body:
        draft.body = payload.edited_body

    draft.recruiter_approved = payload.approved
    draft.approved_by = payload.recruiter_name
    draft.approved_at = datetime.now(timezone.utc)
    draft.status = "approved" if payload.approved else "rejected"

    orchestrator.log_event(
        db,
        actor=payload.recruiter_name,
        action="email_draft_reviewed",
        application_id=draft.application_id,
        details={"draft_id": draft.id, "approved": payload.approved},
    )
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/send", response_model=schemas.EmailDraftRead)
def send_approved_draft(draft_id: int, db: Session = Depends(get_db)):
    draft = db.query(models.EmailDraft).filter(models.EmailDraft.id == draft_id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found.")

    if not draft.recruiter_approved:
        raise HTTPException(
            status_code=403,
            detail="Human-in-the-loop required: draft must be approved by a recruiter before sending.",
        )

    delivery = comm_agent.send_approved_email(
        recipient_email=draft.recipient_email,
        subject=draft.subject,
        body=draft.body,
        recruiter_approved=draft.recruiter_approved,
    )
    draft.status = "sent"
    draft.sent_at = datetime.now(timezone.utc)
    draft.delivery_metadata = delivery

    orchestrator.log_event(
        db,
        actor=draft.approved_by or "recruiter",
        action="email_dispatched",
        application_id=draft.application_id,
        details={"draft_id": draft.id, "delivery": delivery},
    )
    db.commit()
    db.refresh(draft)
    return draft


@router.get("/audit-logs", response_model=list[schemas.AuditLogRead])
def list_audit_logs(limit: int = 100, db: Session = Depends(get_db)):
    return (
        db.query(models.AuditLog)
        .order_by(models.AuditLog.created_at.desc())
        .limit(min(limit, 500))
        .all()
    )
