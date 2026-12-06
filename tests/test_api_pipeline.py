"""End-to-end integration tests for FastAPI pipeline, HITL approval, and n8n webhook."""

import base64
import pymupdf


def _make_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((50, 50 + i * 18), line, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def test_full_end_to_end_pipeline_and_hitl_gate(test_client):
    # 1. Health check
    health = test_client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    # 2. Create Job Description
    job_resp = test_client.post(
        "/api/v1/jobs",
        json={
            "title": "AI/ML Engineer",
            "department": "AI",
            "description": "Develop Python, FastAPI, Machine Learning, and PostgreSQL pipelines.",
            "required_skills": ["Python", "FastAPI", "Machine Learning", "PostgreSQL"],
            "nice_to_have_skills": ["Streamlit"],
            "min_experience_years": 1.0,
        },
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]

    # 3. Ingest via n8n webhook
    pdf_bytes = _make_pdf_bytes(
        [
            "Devika Menon",
            "devika.menon@example.com | +91 9811223344",
            "Skills",
            "Python, FastAPI, Machine Learning, PostgreSQL, Streamlit",
            "Experience",
            "AI Engineer at Innovate (2024 - 2026) - 2 years of experience",
            "Education",
            "B.Tech AI & Data Science",
        ]
    )
    ingest_resp = test_client.post(
        "/api/v1/ingest/email",
        headers={"x-webhook-secret": "test-secret"},
        json={
            "sender_email": "devika.menon@example.com",
            "sender_name": "Devika Menon",
            "subject": "Application for AI/ML Engineer",
            "body": "Please find my attached resume.",
            "message_id": "msg-001",
            "job_id": job_id,
            "attachment_filename": "devika_resume.pdf",
            "attachment_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        },
    )
    assert ingest_resp.status_code == 201
    app_data = ingest_resp.json()
    app_id = app_data["id"]
    draft_id = app_data["email_drafts"][0]["id"]
    assert app_data["category"] == "Strong Match"
    assert app_data["recruiter_review_status"] == "pending_review"
    assert app_data["is_duplicate"] is False

    # 4. Verify HITL blocks sending before recruiter approval
    blocked_send = test_client.post(f"/api/v1/drafts/{draft_id}/send")
    assert blocked_send.status_code == 403

    # 5. Recruiter approves draft and submits review
    approve_resp = test_client.post(
        f"/api/v1/drafts/{draft_id}/approve",
        json={"approved": True, "recruiter_name": "HR Lead"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["recruiter_approved"] is True

    send_resp = test_client.post(f"/api/v1/drafts/{draft_id}/send")
    assert send_resp.status_code == 200
    assert send_resp.json()["status"] == "sent"

    review_resp = test_client.post(
        f"/api/v1/applications/{app_id}/review",
        json={
            "recruiter_review_status": "shortlisted",
            "recruiter_name": "HR Lead",
            "recruiter_notes": "Great portfolio fit.",
        },
    )
    assert review_resp.status_code == 200
    assert review_resp.json()["recruiter_review_status"] == "shortlisted"

    # 6. Duplicate detection via direct upload
    dup_resp = test_client.post(
        "/api/v1/applications/upload",
        data={"job_id": str(job_id)},
        files={"file": ("devika_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["is_duplicate"] is True
    assert dup_resp.json()["duplicate_of_id"] == app_id

    # 7. Analytics & Audit logs check
    analytics = test_client.get("/api/v1/analytics").json()
    assert analytics["total_applications"] >= 2
    assert analytics["duplicate_count"] >= 1

    logs = test_client.get("/api/v1/audit-logs").json()
    assert len(logs) >= 4
