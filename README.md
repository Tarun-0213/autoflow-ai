# AutoFlow AI – Agentic Recruitment Workflow Automation System

**AutoFlow AI** is an end-to-end **Agentic AI Recruitment Automation System** with **Human-in-the-Loop (HITL)** governance. It automates incoming application intake, PDF/DOCX resume parsing, semantic skill matching, explainable candidate categorization, and personalized email draft generation—while ensuring human recruiters always retain final hiring and communication approval.

---

## Key Features

- **Module 1 – Email Monitoring Agent**: Gmail API OAuth2 integration + n8n webhook ingestion to detect job applications, identify target roles, and download resume attachments.
- **Module 2 – Resume Parsing Agent**: Extracts structured candidate JSON (`name`, `email`, `phone`, `education`, `skills`, `experience`, `projects`, `certifications`, `language`) from PDF (**PyMuPDF**) and DOCX (**python-docx**) with optional LLM enhancement (OpenAI / Ollama) and deterministic offline fallback.
- **Module 3 – AI Skill Matching Agent**: Uses **Sentence Transformers** (`all-MiniLM-L6-v2`) and **Scikit-learn** cosine similarity (with automatic TF-IDF cosine fallback) to compute explainable match scores, matched skills, and missing skills.
- **Module 4 – Candidate Classification Agent**: Transparently categorizes applications into `Strong Match`, `Potential Match`, `Needs Review`, or `Not Aligned`—never making autonomous hire/reject decisions.
- **Module 5 – AI Communication Agent**: Generates tailored acknowledgments, interview invitations, missing-info requests, and polite holds, strictly gated behind recruiter approval (`recruiter_approved == True`).
- **Module 6 – Database Management**: SQLAlchemy 2.0 supporting **PostgreSQL** (production) and **SQLite** (zero-setup local quickstart) with multi-JD support, duplicate detection, and immutable audit logs.
- **Module 7 – Streamlit Recruiter Dashboard**: Analytics charts, candidate inspector, resume viewer/downloader, live test uploader, job description manager, and human approval workflow.
- **Security & Guardrails**: Attachment magic-byte & size validation, path traversal sanitization, SHA-256 deduplication, PII masking in logs, and prompt-injection detection/redaction.

---

## System Workflow

```mermaid
flowchart LR
    A[Incoming Gmail Application] --> B[n8n Gmail Trigger / Poller]
    B --> C[FastAPI Backend /ingest/email]
    C --> D[Security Guardrails & Attachment Validation]
    D --> E[Resume Parsing Agent - PyMuPDF / DOCX]
    E --> F[AI Skill Matching Agent - Sentence Transformers + Cosine]
    F --> G[Classification Agent - Explainable Criteria]
    G --> H[(PostgreSQL / SQLite DB)]
    G --> I[AI Communication Agent - Draft Generation]
    I --> J{Human Recruiter Approval in Streamlit}
    J -->|Approved| K[Gmail API Dispatch & Audit Log]
    J -->|Rejected / Hold| L[Recruiter Review Status Logged]
```

---

## Project Structure

```text
autoflow-ai/
├── app/
│   ├── main.py                     # FastAPI entrypoint
│   ├── config.py                   # Environment settings
│   ├── database.py                 # SQLAlchemy engine & session
│   ├── models.py                   # ORM tables (Jobs, Candidates, Applications, Drafts, AuditLogs)
│   ├── schemas.py                  # Pydantic v2 schemas
│   ├── security.py                 # Prompt injection defense, attachment validation, PII masking
│   ├── agents/
│   │   ├── email_monitor.py        # Module 1: Gmail API & webhook parser
│   │   ├── resume_parser.py        # Module 2: PyMuPDF / python-docx + NLP/LLM extractor
│   │   ├── skill_matcher.py        # Module 3: Sentence Transformers + scikit-learn cosine matcher
│   │   ├── classifier.py           # Module 4: Transparent classification agent
│   │   ├── communicator.py         # Module 5: Draft generator & HITL send gate
│   │   └── orchestrator.py         # Coordinates full pipeline & audit logging
│   └── api/routes.py               # REST API endpoints
├── dashboard/app.py                # Module 7: Streamlit Recruiter Dashboard
├── n8n/autoflow_recruitment_workflow.json  # Importable n8n workflow
├── scripts/
│   ├── seed_demo.py                # Generates sample PDF/DOCX resumes & seeds demo DB
│   └── run_gmail_poller.py         # Standalone Gmail inbox poller
├── tests/                          # Pytest unit & integration tests
├── docs/                           # Architecture, Gmail/n8n setup, Interview Q&A
├── docker-compose.yml              # Optional PostgreSQL + n8n containers
├── schema.sql                      # PostgreSQL DDL reference
├── .env.example
└── requirements.txt
```

---

## Quickstart (Windows + VS Code)

### 1. Create & Activate Virtual Environment
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment
```powershell
Copy-Item .env.example .env
```
*(By default `.env` uses local SQLite `./data/autoflow.db` so you can demo immediately. To use PostgreSQL, update `DATABASE_URL` in `.env`.)*

### 3. Seed Sample Resumes & Demo Applications
```powershell
python scripts\seed_demo.py
```

### 4. Start FastAPI Backend (Terminal 1)
```powershell
uvicorn app.main:app --reload
```
Open API docs at: `http://127.0.0.1:8000/docs`

### 5. Start Streamlit Recruiter Dashboard (Terminal 2)
```powershell
.\venv\Scripts\Activate.ps1
streamlit run dashboard\app.py
```
Open Dashboard at: `http://localhost:8501`

### 6. Run Automated Tests
```powershell
pytest -v
```

---

## Additional Documentation

- [Architecture & Scoring Design](docs/architecture.md)
- [Gmail API & n8n Setup Guide](docs/gmail_n8n_setup.md)
- [Resume Project Summary & Interview Q&A](docs/interview_prep.md)
