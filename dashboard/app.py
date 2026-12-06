"""Module 7: Streamlit Recruiter Dashboard for AutoFlow AI."""

import os
import httpx
import pandas as pd
import plotly.express as px
import streamlit as st


API_BASE = os.getenv("AUTOFLOW_API_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="AutoFlow AI – Recruitment Dashboard",
    page_icon="🤖",
    layout="wide",
)


def api_get(path: str, params: dict | None = None):
    resp = httpx.get(f"{API_BASE}{path}", params=params, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


def api_post(path: str, json_data: dict | None = None):
    resp = httpx.post(f"{API_BASE}{path}", json=json_data, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


def main():
    st.title("🤖 AutoFlow AI – Agentic Recruitment Dashboard")
    st.caption(
        "Human-in-the-Loop AI Recruitment Automation | FastAPI • PyMuPDF • Sentence Transformers • PostgreSQL/SQLite • n8n"
    )

    with st.sidebar:
        st.header("Recruiter Session")
        recruiter_name = st.text_input("Recruiter Name", value="Recruiter Admin")
        st.divider()
        try:
            health = api_get("/health")
            st.success(f"Backend Online ({health.get('environment')})")
        except Exception as exc:
            st.error(f"Backend Offline: {exc}")
            st.info("Start FastAPI first:\n`uvicorn app.main:app --reload`")
            st.stop()

    tabs = st.tabs(
        [
            "📊 Overview & Analytics",
            "👥 Candidates & AI Review",
            "📤 Upload / Test Application",
            "💼 Job Descriptions",
            "📜 Audit Logs",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 1: Overview & Analytics
    # ------------------------------------------------------------------
    with tabs[0]:
        analytics = api_get("/api/v1/analytics")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Total Applications", analytics["total_applications"])
        c2.metric("Avg Match Score", f"{analytics['average_match_score']}%")
        c3.metric("Pending Email Approvals", analytics["pending_email_approvals"])
        c4.metric("Duplicates Flagged", analytics["duplicate_count"])
        c5.metric("Security Alerts", analytics["security_flagged_count"])

        st.divider()
        col_left, col_right = st.columns(2)

        with col_left:
            cat_counts = analytics.get("category_counts", {})
            if cat_counts:
                df_cat = pd.DataFrame(
                    {"Category": list(cat_counts.keys()), "Count": list(cat_counts.values())}
                )
                fig = px.pie(
                    df_cat,
                    names="Category",
                    values="Count",
                    title="Applications by AI Category",
                    hole=0.4,
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No applications processed yet.")

        with col_right:
            rev_counts = analytics.get("review_status_counts", {})
            if rev_counts:
                df_rev = pd.DataFrame(
                    {"Review Status": list(rev_counts.keys()), "Count": list(rev_counts.values())}
                )
                fig2 = px.bar(
                    df_rev,
                    x="Review Status",
                    y="Count",
                    title="Human Recruiter Review Status",
                    text="Count",
                )
                st.plotly_chart(fig2, use_container_width=True)
            else:
                st.info("No review history yet.")

    # ------------------------------------------------------------------
    # TAB 2: Candidates, Explainable Match, Resume & Email HITL Approval
    # ------------------------------------------------------------------
    with tabs[1]:
        jobs = api_get("/api/v1/jobs")
        job_map = {"All Jobs": None} | {f"{j['title']} (ID {j['id']})": j["id"] for j in jobs}

        f1, f2, f3 = st.columns(3)
        sel_cat = f1.selectbox(
            "Filter by Category",
            ["All", "Strong Match", "Potential Match", "Needs Review", "Not Aligned"],
        )
        sel_job_label = f2.selectbox("Filter by Job Role", list(job_map.keys()))
        sel_rev = f3.selectbox(
            "Filter by Review Status",
            ["All", "pending_review", "shortlisted", "interview_scheduled", "hold", "rejected_by_human"],
        )

        params = {}
        if sel_cat != "All":
            params["category"] = sel_cat
        if job_map[sel_job_label] is not None:
            params["job_id"] = job_map[sel_job_label]
        if sel_rev != "All":
            params["review_status"] = sel_rev

        apps = api_get("/api/v1/applications", params=params)
        if not apps:
            st.info("No matching applications found.")
        else:
            df_apps = pd.DataFrame(apps)[
                [
                    "id",
                    "candidate_name",
                    "candidate_email",
                    "job_title",
                    "match_score",
                    "category",
                    "recruiter_review_status",
                    "is_duplicate",
                ]
            ]
            st.dataframe(df_apps, use_container_width=True, hide_index=True)

            app_options = {
                f"#{a['id']} | {a['candidate_name']} — {a['job_title']} ({a['match_score']}% | {a['category']})": a["id"]
                for a in apps
            }
            chosen_label = st.selectbox("Select Candidate Application to Inspect", list(app_options.keys()))
            app_id = app_options[chosen_label]
            detail = api_get(f"/api/v1/applications/{app_id}")

            st.divider()
            left, right = st.columns([1.15, 1])

            with left:
                st.subheader(f"👤 {detail['candidate']['full_name']}")
                st.write(
                    f"**Email:** {detail['candidate']['email']} | "
                    f"**Phone:** {detail['candidate'].get('phone') or 'N/A'} | "
                    f"**Language:** {detail['candidate'].get('detected_language', 'en')} | "
                    f"**Experience:** {detail['candidate'].get('experience_years', 0)} yrs"
                )
                if detail["is_duplicate"]:
                    st.warning(f"⚠️ Duplicate application detected (matches Application #{detail.get('duplicate_of_id')}).")
                if detail["security_flags"]:
                    st.error(f"🛡️ Security Flags: {', '.join(detail['security_flags'])}")
                if detail["missing_fields"]:
                    st.info(f"ℹ️ Missing Info Detected: {', '.join(detail['missing_fields'])}")

                st.markdown("#### 🎯 Explainable Skill Matching")
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Overall", f"{detail['match_score']}%")
                m2.metric("Semantic", f"{detail['semantic_score']}%")
                m3.metric("Skill Coverage", f"{detail['skill_coverage_score']}%")
                m4.metric("Experience", f"{detail['experience_score']}%")

                st.write("**Matched Skills:**", ", ".join(detail["matched_skills"]) or "None")
                st.write("**Missing Skills:**", ", ".join(detail["missing_skills"]) or "None")
                st.write(
                    "**AI Rationale:**",
                    detail["match_explanation"].get("classification_rationale", ""),
                )
                st.caption(
                    f"Embedding Engine: `{detail['match_explanation'].get('embedding_backend', 'N/A')}`"
                )

                with st.expander("📄 Parsed Structured Resume JSON & Preview"):
                    st.json(detail["extracted_json"])

                # Resume download
                resume_resp = httpx.get(f"{API_BASE}/api/v1/applications/{app_id}/resume", timeout=20.0)
                if resume_resp.status_code == 200:
                    st.download_button(
                        label=f"⬇️ Download Resume ({detail['resume_filename']})",
                        data=resume_resp.content,
                        file_name=detail["resume_filename"],
                    )

            with right:
                st.subheader("✅ Human Recruiter Decision")
                with st.form(f"review_form_{app_id}"):
                    new_status = st.selectbox(
                        "Recruiter Review Status",
                        [
                            "pending_review",
                            "shortlisted",
                            "interview_scheduled",
                            "hold",
                            "rejected_by_human",
                        ],
                        index=[
                            "pending_review",
                            "shortlisted",
                            "interview_scheduled",
                            "hold",
                            "rejected_by_human",
                        ].index(detail["recruiter_review_status"]),
                    )
                    notes = st.text_area("Recruiter Notes", value=detail.get("recruiter_notes") or "")
                    if st.form_submit_button("Save Recruiter Decision"):
                        api_post(
                            f"/api/v1/applications/{app_id}/review",
                            {
                                "recruiter_review_status": new_status,
                                "recruiter_name": recruiter_name,
                                "recruiter_notes": notes,
                            },
                        )
                        st.success("Recruiter review saved!")
                        st.rerun()

                st.subheader("✉️ AI Email Draft (Approval Gate)")
                for draft in detail.get("email_drafts", []):
                    st.markdown(
                        f"**Draft #{draft['id']}** (`{draft['draft_type']}`) — Status: **{draft['status']}**"
                    )
                    subj = st.text_input("Subject", value=draft["subject"], key=f"subj_{draft['id']}")
                    body = st.text_area("Body", value=draft["body"], height=210, key=f"body_{draft['id']}")

                    b1, b2, b3 = st.columns(3)
                    if b1.button("👍 Approve Draft", key=f"app_{draft['id']}"):
                        api_post(
                            f"/api/v1/drafts/{draft['id']}/approve",
                            {
                                "approved": True,
                                "recruiter_name": recruiter_name,
                                "edited_subject": subj,
                                "edited_body": body,
                            },
                        )
                        st.success("Draft approved by recruiter!")
                        st.rerun()

                    if b2.button("👎 Reject Draft", key=f"rej_{draft['id']}"):
                        api_post(
                            f"/api/v1/drafts/{draft['id']}/approve",
                            {
                                "approved": False,
                                "recruiter_name": recruiter_name,
                                "edited_subject": subj,
                                "edited_body": body,
                            },
                        )
                        st.warning("Draft marked rejected.")
                        st.rerun()

                    if b3.button(
                        "🚀 Send Email",
                        key=f"send_{draft['id']}",
                        disabled=not draft["recruiter_approved"] or draft["status"] == "sent",
                    ):
                        res = api_post(f"/api/v1/drafts/{draft['id']}/send")
                        st.success(f"Email dispatched ({res['status']})!")
                        st.rerun()

    # ------------------------------------------------------------------
    # TAB 3: Upload / Simulate Application
    # ------------------------------------------------------------------
    with tabs[2]:
        st.subheader("📤 Upload Resume & Run Agentic Pipeline")
        jobs = api_get("/api/v1/jobs", params={"active_only": True})
        if not jobs:
            st.warning("Create a Job Description in the 'Job Descriptions' tab first.")
        else:
            job_choices = {f"{j['title']} (ID {j['id']})": j["id"] for j in jobs}
            with st.form("upload_form"):
                selected_job = st.selectbox("Target Job Role", list(job_choices.keys()))
                sender_name = st.text_input("Candidate Name (optional fallback)")
                sender_email = st.text_input("Candidate Email (optional fallback)")
                uploaded_file = st.file_uploader("Upload Resume (PDF, DOCX, or TXT)", type=["pdf", "docx", "txt"])
                submitted = st.form_submit_button("Run AutoFlow AI Pipeline")

                if submitted:
                    if not uploaded_file:
                        st.error("Please choose a resume file first.")
                    else:
                        files = {"file": (uploaded_file.name, uploaded_file.getvalue())}
                        data = {
                            "job_id": str(job_choices[selected_job]),
                            "sender_name": sender_name,
                            "sender_email": sender_email,
                        }
                        resp = httpx.post(
                            f"{API_BASE}/api/v1/applications/upload",
                            files=files,
                            data=data,
                            timeout=60.0,
                        )
                        if resp.status_code == 201:
                            result = resp.json()
                            st.success(
                                f"Processed Application #{result['id']} → "
                                f"{result['category']} ({result['match_score']}%)"
                            )
                        else:
                            st.error(f"Error {resp.status_code}: {resp.text}")

    # ------------------------------------------------------------------
    # TAB 4: Job Descriptions Manager
    # ------------------------------------------------------------------
    with tabs[3]:
        st.subheader("💼 Active Job Descriptions")
        jobs = api_get("/api/v1/jobs")
        for j in jobs:
            with st.expander(f"#{j['id']} — {j['title']} ({j['department']}) | Min Exp: {j['min_experience_years']} yrs"):
                st.write(j["description"])
                st.write("**Required Skills:**", ", ".join(j["required_skills"]))
                st.write("**Nice-to-Have Skills:**", ", ".join(j["nice_to_have_skills"]))

        st.divider()
        st.subheader("➕ Add New Job Description")
        with st.form("new_job_form"):
            title = st.text_input("Job Title", placeholder="e.g., Junior AI/ML Engineer")
            dept = st.text_input("Department", value="Engineering")
            desc = st.text_area("Job Description", height=120)
            req_skills_raw = st.text_input("Required Skills (comma-separated)", placeholder="Python, FastAPI, Machine Learning, SQL")
            nice_skills_raw = st.text_input("Nice-to-Have Skills (comma-separated)", placeholder="Docker, Streamlit, n8n")
            min_exp = st.number_input("Minimum Experience (years)", min_value=0.0, max_value=20.0, value=1.0, step=0.5)
            if st.form_submit_button("Create Job Role"):
                payload = {
                    "title": title,
                    "department": dept,
                    "description": desc,
                    "required_skills": [s.strip() for s in req_skills_raw.split(",") if s.strip()],
                    "nice_to_have_skills": [s.strip() for s in nice_skills_raw.split(",") if s.strip()],
                    "min_experience_years": min_exp,
                }
                api_post("/api/v1/jobs", payload)
                st.success(f"Created job role: {title}")
                st.rerun()

    # ------------------------------------------------------------------
    # TAB 5: Audit Logs
    # ------------------------------------------------------------------
    with tabs[4]:
        st.subheader("📜 System & Human Decision Audit Trail")
        logs = api_get("/api/v1/audit-logs", params={"limit": 100})
        if logs:
            st.dataframe(pd.DataFrame(logs), use_container_width=True, hide_index=True)
        else:
            st.info("No audit events recorded yet.")


if __name__ == "__main__":
    main()
