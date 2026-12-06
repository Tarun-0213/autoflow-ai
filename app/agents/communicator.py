"""Module 5: AI Communication Agent (Draft generation + Human-Approved Email Sending)."""

import base64
from email.message import EmailMessage
from typing import Any

import httpx

from app.config import get_settings


class CommunicationAgent:
    """
    Generates personalized email drafts for candidates and enforces a strict
    Human-in-the-Loop (HITL) gate: no email can be dispatched without recruiter approval.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def generate_draft(
        self,
        draft_type: str,
        candidate_name: str,
        candidate_email: str,
        job_title: str,
        category: str,
        matched_skills: list[str],
        missing_skills: list[str],
        missing_fields: list[str],
    ) -> dict[str, str]:
        """Generate a personalized email subject and body (LLM-enhanced or clean template)."""
        llm_draft = self._try_llm_draft(
            draft_type=draft_type,
            candidate_name=candidate_name,
            job_title=job_title,
            category=category,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            missing_fields=missing_fields,
        )
        if llm_draft:
            return llm_draft

        return self._template_draft(
            draft_type=draft_type,
            candidate_name=candidate_name,
            job_title=job_title,
            matched_skills=matched_skills,
            missing_fields=missing_fields,
        )

    def _template_draft(
        self,
        draft_type: str,
        candidate_name: str,
        job_title: str,
        matched_skills: list[str],
        missing_fields: list[str],
    ) -> dict[str, str]:
        first_name = candidate_name.split()[0] if candidate_name else "Candidate"
        highlights = ", ".join(matched_skills[:4]) if matched_skills else "your technical background"

        if draft_type == "interview_invitation":
            subject = f"Interview Invitation: {job_title} Application"
            body = (
                f"Dear {first_name},\n\n"
                f"Thank you for applying for the {job_title} position with our team.\n\n"
                f"Our recruitment team was impressed by your experience with {highlights}, "
                "and we would love to invite you for an introductory interview.\n\n"
                "Please reply with two or three time slots that work best for you over the next "
                "few business days.\n\n"
                "Best regards,\nRecruitment Team"
            )
        elif draft_type == "missing_info_request":
            missing_str = ", ".join(missing_fields) if missing_fields else "updated resume details"
            subject = f"Action Needed: Additional Details for Your {job_title} Application"
            body = (
                f"Dear {first_name},\n\n"
                f"Thank you for submitting your application for the {job_title} role.\n\n"
                "While reviewing your application, we noticed that some information could not be "
                f"parsed clearly ({missing_str}). Could you please reply to this email with an "
                "updated PDF/DOCX resume or the missing details so our team can complete your review?\n\n"
                "Best regards,\nRecruitment Team"
            )
        elif draft_type == "polite_hold":
            subject = f"Update on Your {job_title} Application"
            body = (
                f"Dear {first_name},\n\n"
                f"Thank you for taking the time to apply for the {job_title} position.\n\n"
                "After careful review, we are keeping your profile on file while we evaluate "
                "candidates whose current skill set more closely aligns with this specific role's "
                "immediate requirements. We appreciate your interest and encourage you to apply "
                "for future openings.\n\n"
                "Warm regards,\nRecruitment Team"
            )
        else:  # acknowledgment
            subject = f"Application Received: {job_title}"
            body = (
                f"Dear {first_name},\n\n"
                f"Thank you for applying for the {job_title} position!\n\n"
                f"We have received your resume and noted your background in {highlights}. "
                "Our hiring team is currently reviewing applications and will follow up with next steps soon.\n\n"
                "Best regards,\nRecruitment Team"
            )

        return {"subject": subject, "body": body}

    def _try_llm_draft(
        self,
        draft_type: str,
        candidate_name: str,
        job_title: str,
        category: str,
        matched_skills: list[str],
        missing_skills: list[str],
        missing_fields: list[str],
    ) -> dict[str, str] | None:
        provider = self.settings.llm_provider.lower().strip()
        if provider == "none":
            return None

        prompt = (
            "Write a concise, professional recruitment email draft as JSON with keys 'subject' and 'body'. "
            f"Draft type: {draft_type}. Candidate: {candidate_name}. Role: {job_title}. "
            f"Category: {category}. Highlighted skills: {matched_skills[:5]}. "
            f"Missing fields (if any): {missing_fields}. "
            "Be warm, respectful, and never mention internal AI scores."
        )
        try:
            import json

            if provider == "openai" and self.settings.llm_api_key:
                resp = httpx.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self.settings.llm_api_key}"},
                    json={
                        "model": self.settings.llm_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.3,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=20.0,
                )
                resp.raise_for_status()
                data = json.loads(resp.json()["choices"][0]["message"]["content"])
                if "subject" in data and "body" in data:
                    return {"subject": str(data["subject"]), "body": str(data["body"])}

            if provider == "ollama":
                resp = httpx.post(
                    f"{self.settings.ollama_base_url.rstrip('/')}/api/generate",
                    json={
                        "model": self.settings.llm_model,
                        "prompt": prompt,
                        "format": "json",
                        "stream": False,
                    },
                    timeout=30.0,
                )
                resp.raise_for_status()
                data = json.loads(resp.json().get("response", "{}"))
                if "subject" in data and "body" in data:
                    return {"subject": str(data["subject"]), "body": str(data["body"])}
        except Exception:
            return None
        return None

    def send_approved_email(
        self,
        recipient_email: str,
        subject: str,
        body: str,
        recruiter_approved: bool,
    ) -> dict[str, Any]:
        """
        Dispatch an approved email via Gmail API if credentials exist, or simulate
        safe delivery in local demo mode. Raises PermissionError if not approved.
        """
        if not recruiter_approved:
            raise PermissionError(
                "Human-in-the-loop guardrail: cannot send email without recruiter approval."
            )

        from pathlib import Path

        if Path(self.settings.gmail_token_file).exists():
            from app.agents.email_monitor import EmailMonitoringAgent

            service = EmailMonitoringAgent()._get_gmail_service()
            msg = EmailMessage()
            msg["To"] = recipient_email
            msg["Subject"] = subject
            msg.set_content(body)
            encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
            sent = (
                service.users()
                .messages()
                .send(userId="me", body={"raw": encoded})
                .execute()
            )
            return {
                "mode": "gmail_api",
                "gmail_message_id": sent.get("id"),
                "status": "sent",
            }

        return {
            "mode": "local_demo_outbox",
            "status": "simulated_sent",
            "note": "Gmail OAuth token not configured; marked sent in local demo mode.",
        }
