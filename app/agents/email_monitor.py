"""Module 1: Email Monitoring Agent (Gmail API + incoming application detection)."""

import base64
import email.utils
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.security import scan_and_sanitize_text


APPLICATION_KEYWORDS = [
    "application",
    "applying",
    "apply",
    "resume",
    "cv",
    "candidate",
    "position",
    "role",
    "developer",
    "engineer",
    "analyst",
    "intern",
    "job",
]


@dataclass
class ParsedEmailApplication:
    """Normalized representation of an incoming recruitment email."""

    sender_email: str
    sender_name: str
    subject: str
    body: str
    message_id: str | None = None
    identified_role: str | None = None
    attachment_filename: str | None = None
    attachment_bytes: bytes | None = None
    security_flags: list[str] = field(default_factory=list)


class EmailMonitoringAgent:
    """Monitors Gmail (via OAuth2 API) or parses webhook payloads from n8n."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @staticmethod
    def is_job_application(subject: str, body: str, has_attachment: bool) -> bool:
        """Heuristic filter to detect whether an email is a job application."""
        text = f"{subject} {body}".lower()
        keyword_hit = any(kw in text for kw in APPLICATION_KEYWORDS)
        return keyword_hit or has_attachment

    @staticmethod
    def identify_job_role(subject: str, body: str, available_roles: list[str] | None = None) -> str | None:
        """Extract the target job role from email subject/body."""
        combined = f"{subject}\n{body}"

        if available_roles:
            lowered = combined.lower()
            for role in available_roles:
                if role.lower() in lowered:
                    return role

        patterns = [
            r"(?:applying\s+for|application\s+for|role\s*:|position\s*:)\s*(?:the\s+)?([A-Za-z0-9 /\-+#]+?)(?:\s+role|\s+position|\s+at|\n|\.|$)",
            r"re:\s*([A-Za-z0-9 /\-+#]+?)(?:\s+application|\n|$)",
        ]
        for pattern in patterns:
            match = re.search(pattern, combined, re.IGNORECASE)
            if match:
                candidate_role = match.group(1).strip(" -:")
                if 2 <= len(candidate_role) <= 80:
                    return candidate_role
        return None

    def parse_webhook_payload(
        self,
        sender_email: str,
        sender_name: str | None,
        subject: str,
        body: str,
        message_id: str | None = None,
        applied_role: str | None = None,
        attachment_filename: str | None = None,
        attachment_base64: str | None = None,
        available_roles: list[str] | None = None,
    ) -> ParsedEmailApplication:
        """Convert an n8n/API email payload into a sanitized ParsedEmailApplication."""
        parsed_name, parsed_addr = email.utils.parseaddr(sender_email)
        clean_email = (parsed_addr or sender_email).strip().lower()
        clean_name = (sender_name or parsed_name or clean_email.split("@")[0]).strip()

        clean_subject, subj_flags = scan_and_sanitize_text(subject)
        clean_body, body_flags = scan_and_sanitize_text(body)

        att_bytes: bytes | None = None
        if attachment_base64:
            att_bytes = base64.b64decode(attachment_base64)

        role = applied_role or self.identify_job_role(clean_subject, clean_body, available_roles)

        return ParsedEmailApplication(
            sender_email=clean_email,
            sender_name=clean_name,
            subject=clean_subject,
            body=clean_body,
            message_id=message_id,
            identified_role=role,
            attachment_filename=attachment_filename,
            attachment_bytes=att_bytes,
            security_flags=subj_flags + body_flags,
        )

    def _get_gmail_service(self) -> Any:
        """Authenticate and return a Gmail API service client using OAuth2."""
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        scopes = [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.send",
        ]
        creds = None
        token_path = Path(self.settings.gmail_token_file)
        creds_path = Path(self.settings.gmail_credentials_file)

        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), scopes)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not creds_path.exists():
                    raise FileNotFoundError(
                        f"Gmail credentials file not found at '{creds_path}'. "
                        "Download OAuth2 credentials from Google Cloud Console."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), scopes)
                creds = flow.run_local_server(port=0)
            token_path.write_text(creds.to_json(), encoding="utf-8")

        return build("gmail", "v1", credentials=creds)

    def fetch_unread_applications(
        self,
        max_results: int = 10,
        available_roles: list[str] | None = None,
        mark_as_read: bool = False,
    ) -> list[ParsedEmailApplication]:
        """Poll Gmail inbox for unread job application emails with resume attachments."""
        service = self._get_gmail_service()
        results = (
            service.users()
            .messages()
            .list(userId="me", q=self.settings.gmail_poll_query, maxResults=max_results)
            .execute()
        )
        messages = results.get("messages", [])
        parsed_apps: list[ParsedEmailApplication] = []

        for msg_meta in messages:
            msg = (
                service.users()
                .messages()
                .get(userId="me", id=msg_meta["id"], format="full")
                .execute()
            )
            payload = msg.get("payload", {})
            headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
            sender_raw = headers.get("from", "")
            subject = headers.get("subject", "(No Subject)")

            body_text, att_name, att_bytes = self._extract_gmail_parts(
                service, msg_meta["id"], payload
            )

            if not self.is_job_application(subject, body_text, bool(att_bytes)):
                continue

            parsed = self.parse_webhook_payload(
                sender_email=sender_raw,
                sender_name=None,
                subject=subject,
                body=body_text,
                message_id=msg_meta["id"],
                attachment_filename=att_name,
                attachment_base64=base64.b64encode(att_bytes).decode("ascii")
                if att_bytes
                else None,
                available_roles=available_roles,
            )
            parsed_apps.append(parsed)

            if mark_as_read:
                service.users().messages().modify(
                    userId="me", id=msg_meta["id"], body={"removeLabelIds": ["UNREAD"]}
                ).execute()

        return parsed_apps

    def _extract_gmail_parts(
        self, service: Any, msg_id: str, payload: dict[str, Any]
    ) -> tuple[str, str | None, bytes | None]:
        """Recursively extract plain-text body and first valid resume attachment from Gmail payload."""
        body_chunks: list[str] = []
        att_filename: str | None = None
        att_bytes: bytes | None = None

        def walk(part: dict[str, Any]) -> None:
            nonlocal att_filename, att_bytes
            mime = part.get("mimeType", "")
            filename = part.get("filename")
            body = part.get("body", {})

            if filename and att_bytes is None:
                lower_fn = filename.lower()
                if lower_fn.endswith((".pdf", ".docx", ".txt")):
                    att_filename = filename
                    if "data" in body:
                        att_bytes = base64.urlsafe_b64decode(body["data"])
                    elif "attachmentId" in body:
                        att = (
                            service.users()
                            .messages()
                            .attachments()
                            .get(userId="me", messageId=msg_id, id=body["attachmentId"])
                            .execute()
                        )
                        att_bytes = base64.urlsafe_b64decode(att["data"])

            if mime == "text/plain" and "data" in body:
                decoded = base64.urlsafe_b64decode(body["data"]).decode("utf-8", errors="ignore")
                body_chunks.append(decoded)

            for sub in part.get("parts", []) or []:
                walk(sub)

        walk(payload)
        return "\n".join(body_chunks), att_filename, att_bytes
