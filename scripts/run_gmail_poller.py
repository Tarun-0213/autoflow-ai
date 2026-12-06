"""Standalone Gmail Inbox Poller using Module 1 (EmailMonitoringAgent) + Orchestrator."""

from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import models  # noqa: E402
from app.agents.email_monitor import EmailMonitoringAgent  # noqa: E402
from app.agents.orchestrator import RecruitmentOrchestrator  # noqa: E402
from app.database import SessionLocal, init_db  # noqa: E402


def poll_once(mark_as_read: bool = False) -> None:
    init_db()
    db = SessionLocal()
    monitor = EmailMonitoringAgent()
    orchestrator = RecruitmentOrchestrator()

    try:
        roles = [j.title for j in db.query(models.JobDescription).filter_by(is_active=True).all()]
        emails = monitor.fetch_unread_applications(
            max_results=10, available_roles=roles, mark_as_read=mark_as_read
        )
        print(f"Found {len(emails)} unread application email(s).")
        for item in emails:
            if not item.attachment_bytes or not item.attachment_filename:
                print(f"Skipping '{item.subject}' (no resume attachment).")
                continue
            app_obj = orchestrator.process_application(
                db=db,
                filename=item.attachment_filename,
                file_bytes=item.attachment_bytes,
                applied_role=item.identified_role,
                source_channel="gmail_poller",
                source_message_id=item.message_id,
                sender_email=item.sender_email,
                sender_name=item.sender_name,
                email_subject=item.subject,
                email_body=item.body,
                pre_security_flags=item.security_flags,
            )
            print(
                f"Processed Application #{app_obj.id}: {app_obj.candidate.full_name} "
                f"-> {app_obj.category} ({app_obj.match_score}%)"
            )
    finally:
        db.close()


if __name__ == "__main__":
    poll_once(mark_as_read=False)
