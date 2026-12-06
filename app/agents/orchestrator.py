"""Agentic Workflow Orchestrator coordinating Modules 1 through 6."""

import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app import models
from app.agents.classifier import CandidateClassificationAgent
from app.agents.communicator import CommunicationAgent
from app.agents.email_monitor import EmailMonitoringAgent
from app.agents.resume_parser import ResumeParsingAgent
from app.agents.skill_matcher import SkillMatchingAgent
from app.config import get_settings
from app.security import mask_email, validate_attachment


class RecruitmentOrchestrator:
    """Runs the end-to-end AutoFlow AI pipeline for a single incoming application."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.email_agent = EmailMonitoringAgent()
        self.parser_agent = ResumeParsingAgent()
        self.matcher_agent = SkillMatchingAgent()
        self.classifier_agent = CandidateClassificationAgent()
        self.comm_agent = CommunicationAgent()

    @staticmethod
    def log_event(
        db: Session,
        actor: str,
        action: str,
        details: dict[str, Any],
        application_id: int | None = None,
    ) -> models.AuditLog:
        entry = models.AuditLog(
            application_id=application_id,
            actor=actor,
            action=action,
            details=details,
        )
        db.add(entry)
        db.flush()
        return entry

    def resolve_job(
        self,
        db: Session,
        job_id: int | None = None,
        applied_role: str | None = None,
    ) -> models.JobDescription:
        """Select the target JobDescription by ID, title match, or active default."""
        if job_id is not None:
            job = db.query(models.JobDescription).filter(models.JobDescription.id == job_id).first()
            if job:
                return job

        active_jobs = (
            db.query(models.JobDescription)
            .filter(models.JobDescription.is_active.is_(True))
            .order_by(models.JobDescription.id.asc())
            .all()
        )
        if not active_jobs:
            raise ValueError("No active Job Descriptions exist in the database. Create a job first.")

        if applied_role:
            role_low = applied_role.lower()
            for job in active_jobs:
                if role_low in job.title.lower() or job.title.lower() in role_low:
                    return job

        return active_jobs[0]

    def process_application(
        self,
        db: Session,
        filename: str,
        file_bytes: bytes,
        job_id: int | None = None,
        applied_role: str | None = None,
        source_channel: str = "manual_upload",
        source_message_id: str | None = None,
        sender_email: str | None = None,
        sender_name: str | None = None,
        email_subject: str | None = None,
        email_body: str | None = None,
        pre_security_flags: list[str] | None = None,
    ) -> models.Application:
        """
        Execute the complete agentic pipeline:
        1. Attachment security validation & deduplication hash
        2. Save resume securely to disk
        3. Parse resume into structured JSON (PyMuPDF/DOCX + NLP/LLM)
        4. Semantic Skill Matching (Sentence Transformers + Cosine Similarity)
        5. Candidate Classification (Explainable & HITL-safe)
        6. Persist Candidate, Application, EmailDraft & AuditLog
        """
        job = self.resolve_job(db, job_id=job_id, applied_role=applied_role)

        # 1. Security validation on attachment
        safe_name, resume_hash = validate_attachment(
            filename, file_bytes, max_size_mb=self.settings.max_upload_size_mb
        )
        stored_filename = f"{uuid.uuid4().hex[:10]}_{safe_name}"
        stored_path = self.settings.upload_path / stored_filename
        stored_path.write_bytes(file_bytes)

        # 2. Resume parsing (Module 2)
        parsed = self.parser_agent.parse_resume(
            stored_path,
            fallback_name=sender_name,
            fallback_email=sender_email,
        )
        candidate_email = (parsed.get("email") or sender_email or f"unknown-{uuid.uuid4().hex[:6]}@example.com").lower()
        candidate_name = parsed.get("full_name") or sender_name or "Unknown Candidate"

        security_flags = list(dict.fromkeys((pre_security_flags or []) + parsed.get("security_flags", [])))

        # 3. Upsert Candidate record
        candidate = db.query(models.Candidate).filter(models.Candidate.email == candidate_email).first()
        if not candidate:
            candidate = models.Candidate(
                full_name=candidate_name,
                email=candidate_email,
                phone=parsed.get("phone"),
                education=parsed.get("education", []),
                skills=parsed.get("skills", []),
                experience=parsed.get("experience", []),
                experience_years=float(parsed.get("experience_years", 0.0)),
                projects=parsed.get("projects", []),
                certifications=parsed.get("certifications", []),
                detected_language=parsed.get("detected_language", "en"),
            )
            db.add(candidate)
            db.flush()
        else:
            # Refresh latest extracted details
            candidate.full_name = candidate_name or candidate.full_name
            candidate.phone = parsed.get("phone") or candidate.phone
            if parsed.get("skills"):
                candidate.skills = list(dict.fromkeys(candidate.skills + parsed["skills"]))
            if parsed.get("education"):
                candidate.education = parsed["education"]
            if parsed.get("experience"):
                candidate.experience = parsed["experience"]
            candidate.experience_years = max(
                candidate.experience_years, float(parsed.get("experience_years", 0.0))
            )

        # 4. Duplicate detection (same resume hash OR same candidate + job)
        existing_dup = (
            db.query(models.Application)
            .filter(
                (models.Application.resume_hash == resume_hash)
                | (
                    (models.Application.candidate_id == candidate.id)
                    & (models.Application.job_id == job.id)
                )
            )
            .order_by(models.Application.id.asc())
            .first()
        )
        is_duplicate = existing_dup is not None
        duplicate_of_id = existing_dup.id if existing_dup else None

        # 5. AI Skill Matching (Module 3)
        match_result = self.matcher_agent.match_candidate(
            candidate_profile=parsed,
            job_title=job.title,
            job_description=job.description,
            required_skills=job.required_skills or [],
            nice_to_have_skills=job.nice_to_have_skills or [],
            min_experience_years=job.min_experience_years,
        )

        # 6. Candidate Classification (Module 4)
        classification = self.classifier_agent.classify(
            match_score=match_result.overall_score,
            skill_coverage_score=match_result.skill_coverage_score,
            missing_fields=parsed.get("missing_fields", []),
            security_flags=security_flags,
        )

        explanation_payload = dict(match_result.explanation)
        explanation_payload["classification_rationale"] = classification.rationale
        explanation_payload["classification_criteria"] = classification.criteria_evaluated

        application = models.Application(
            candidate_id=candidate.id,
            job_id=job.id,
            source_channel=source_channel,
            source_message_id=source_message_id,
            email_subject=email_subject,
            email_body_sanitized=email_body,
            resume_filename=safe_name,
            resume_path=str(stored_path),
            resume_hash=resume_hash,
            extracted_json=parsed,
            missing_fields=parsed.get("missing_fields", []),
            match_score=match_result.overall_score,
            semantic_score=match_result.semantic_score,
            skill_coverage_score=match_result.skill_coverage_score,
            experience_score=match_result.experience_score,
            matched_skills=match_result.matched_skills,
            missing_skills=match_result.missing_skills,
            match_explanation=explanation_payload,
            category=classification.category,
            application_status="duplicate_flagged" if is_duplicate else "processed",
            recruiter_review_status="pending_review",
            is_duplicate=is_duplicate,
            duplicate_of_id=duplicate_of_id,
            security_flags=security_flags,
        )
        db.add(application)
        db.flush()

        # 7. AI Communication Draft Generation (Module 5 - strictly pending human approval)
        draft_content = self.comm_agent.generate_draft(
            draft_type=classification.recommended_draft_type,
            candidate_name=candidate.full_name,
            candidate_email=candidate.email,
            job_title=job.title,
            category=classification.category,
            matched_skills=match_result.matched_skills,
            missing_skills=match_result.missing_skills,
            missing_fields=parsed.get("missing_fields", []),
        )
        draft = models.EmailDraft(
            application_id=application.id,
            draft_type=classification.recommended_draft_type,
            recipient_email=candidate.email,
            subject=draft_content["subject"],
            body=draft_content["body"],
            status="pending_approval",
            recruiter_approved=False,
        )
        db.add(draft)

        # 8. Audit Log
        self.log_event(
            db,
            actor="orchestrator_agent",
            action="application_processed",
            application_id=application.id,
            details={
                "candidate_email_masked": mask_email(candidate.email),
                "job_title": job.title,
                "category": classification.category,
                "match_score": match_result.overall_score,
                "is_duplicate": is_duplicate,
                "security_flags": security_flags,
                "draft_type": classification.recommended_draft_type,
            },
        )

        db.commit()
        db.refresh(application)
        return application
