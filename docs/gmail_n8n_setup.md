# Gmail API & n8n Setup Guide

## Part A: Gmail OAuth2 Credentials
1. Open [Google Cloud Console](https://console.cloud.google.com/) and create a new project (e.g., `AutoFlow-AI`).
2. Navigate to **APIs & Services → Library**, search for **Gmail API**, and click **Enable**.
3. Go to **APIs & Services → OAuth consent screen**:
   - Choose **External** (or Internal if Workspace).
   - Add your Gmail address under **Test users**.
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Desktop app**.
   - Download the JSON file and save it as `credentials.json` inside the `autoflow-ai/` root folder.
   - *(Never commit `credentials.json` or `token.json` to Git; `.gitignore` already excludes them.)*
5. Run the standalone poller once to authorize via browser:
   ```powershell
   python scripts\run_gmail_poller.py
   ```

---

## Part B: n8n Workflow Setup
1. Start n8n locally (via Docker Compose `docker compose up -d` or `npx n8n`).
2. Open `http://localhost:5678` in your browser.
3. Click **Workflows → Import from File** and select `n8n/autoflow_recruitment_workflow.json`.
4. Open the **Gmail Trigger (New Applications)** node and connect your Google Gmail OAuth2 credential.
5. Ensure the FastAPI server is running (`uvicorn app.main:app --reload`) and `N8N_WEBHOOK_SECRET` matches between `.env` and n8n.
6. Activate the workflow!

---

## Part C: Switching to PostgreSQL
1. Start PostgreSQL (e.g., `docker compose up -d postgres` or local PostgreSQL installer).
2. Update `.env`:
   ```env
   DATABASE_URL=postgresql+psycopg://autoflow:autoflow_pass@localhost:5432/autoflow_db
   ```
3. Restart FastAPI—SQLAlchemy `init_db()` automatically creates all tables matching `schema.sql`.
