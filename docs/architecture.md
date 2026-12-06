# AutoFlow AI – Architecture & Design

## High-Level System Architecture

```mermaid
flowchart TB
    subgraph Intake["1. Intake & Orchestration"]
        Gmail["Gmail Inbox"] --> n8n["n8n Workflow"]
        n8n -->|"POST /api/v1/ingest/email"| API["FastAPI Backend"]
        UIUpload["Streamlit Direct Upload"] -->|"POST /api/v1/applications/upload"| API
    end

    subgraph Agents["2. Agentic Processing Pipeline"]
        API --> Sec["Security Guardrails\n(Magic Bytes, Size, Prompt Injection)"]
        Sec --> Parser["Resume Parsing Agent\n(PyMuPDF, python-docx, Hybrid NLP/LLM)"]
        Parser --> Matcher["Skill Matching Agent\n(Sentence Transformers + Cosine Similarity)"]
        Matcher --> Cls["Classification Agent\n(Explainable Thresholds, No Auto-Reject)"]
        Cls --> Comm["Communication Agent\n(Personalized Drafts, HITL Gated)"]
    end

    subgraph Storage["3. Persistence & Audit"]
        ORM["SQLAlchemy 2.0"] --> DB[("PostgreSQL / SQLite")]
        ORM --> Audit["Immutable Audit Logs"]
    end

    subgraph HumanLoop["4. Human-in-the-Loop Control"]
        Dashboard["Streamlit Recruiter Dashboard"] -->|"Review & Approve"| API
        API -->|"Send Only If Approved"| GmailSend["Gmail API / Demo Outbox"]
    end

    Comm --> ORM
    Dashboard <--> API
```

---

## Explainable Match Score Formula

The **Skill Matching Agent** computes a transparent weighted score out of 100:

$$\text{Match Score} = \min\big(100,\; 0.55 \times \text{Skill Coverage} + 0.30 \times \text{Semantic Similarity} + 0.15 \times \text{Experience Alignment} + \text{Nice-to-Have Bonus}\big)$$

- **Skill Coverage (55%)**: Percentage of required JD skills matched either explicitly or semantically ($\text{cosine similarity} \ge 0.62$).
- **Semantic Similarity (30%)**: Cosine similarity between candidate profile embeddings and the full job description using `all-MiniLM-L6-v2` (with automatic scikit-learn TF-IDF fallback offline).
- **Experience Alignment (15%)**: Ratio of candidate years of experience against the role's minimum experience requirement.
- **Nice-to-Have Bonus**: $+1.5$ per matched bonus skill, capped at $+5.0$.

---

## Classification Thresholds (Non-Autonomous)

| Category | Criteria | Recommended Draft |
| --- | --- | --- |
| **Strong Match** | Overall $\ge 72\%$ and Skill Coverage $\ge 65\%$ (no security/readability flags) | Interview Invitation |
| **Potential Match** | $48\% \le \text{Overall} < 72\%$ | Application Acknowledgment |
| **Needs Review** | $30\% \le \text{Overall} < 48\%$, OR $\ge 3$ missing fields, OR security/readability flag | Missing Info Request / Manual Check |
| **Not Aligned** | Overall $< 30\%$ | Polite Hold (never auto-sent!) |
