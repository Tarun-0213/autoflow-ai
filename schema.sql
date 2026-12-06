-- PostgreSQL Schema Reference for AutoFlow AI
-- Note: SQLAlchemy init_db() also creates these tables automatically on startup.

CREATE TABLE IF NOT EXISTS job_descriptions (
    id SERIAL PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    department VARCHAR(120) DEFAULT 'Engineering',
    description TEXT NOT NULL,
    required_skills JSONB DEFAULT '[]'::jsonb,
    nice_to_have_skills JSONB DEFAULT '[]'::jsonb,
    min_experience_years DOUBLE PRECISION DEFAULT 0.0,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS candidates (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(200) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(60),
    education JSONB DEFAULT '[]'::jsonb,
    skills JSONB DEFAULT '[]'::jsonb,
    experience JSONB DEFAULT '[]'::jsonb,
    experience_years DOUBLE PRECISION DEFAULT 0.0,
    projects JSONB DEFAULT '[]'::jsonb,
    certifications JSONB DEFAULT '[]'::jsonb,
    detected_language VARCHAR(20) DEFAULT 'en',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS applications (
    id SERIAL PRIMARY KEY,
    candidate_id INTEGER NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
    job_id INTEGER NOT NULL REFERENCES job_descriptions(id) ON DELETE CASCADE,
    source_channel VARCHAR(50) DEFAULT 'manual_upload',
    source_message_id VARCHAR(255),
    email_subject VARCHAR(300),
    email_body_sanitized TEXT,
    resume_filename VARCHAR(255) NOT NULL,
    resume_path VARCHAR(500) NOT NULL,
    resume_hash VARCHAR(64) NOT NULL,
    extracted_json JSONB DEFAULT '{}'::jsonb,
    missing_fields JSONB DEFAULT '[]'::jsonb,
    match_score DOUBLE PRECISION DEFAULT 0.0,
    semantic_score DOUBLE PRECISION DEFAULT 0.0,
    skill_coverage_score DOUBLE PRECISION DEFAULT 0.0,
    experience_score DOUBLE PRECISION DEFAULT 0.0,
    matched_skills JSONB DEFAULT '[]'::jsonb,
    missing_skills JSONB DEFAULT '[]'::jsonb,
    match_explanation JSONB DEFAULT '{}'::jsonb,
    category VARCHAR(50) DEFAULT 'Needs Review',
    application_status VARCHAR(50) DEFAULT 'processed',
    recruiter_review_status VARCHAR(50) DEFAULT 'pending_review',
    recruiter_notes TEXT,
    reviewed_by VARCHAR(120),
    reviewed_at TIMESTAMPTZ,
    is_duplicate BOOLEAN DEFAULT FALSE,
    duplicate_of_id INTEGER,
    security_flags JSONB DEFAULT '[]'::jsonb,
    applied_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS email_drafts (
    id SERIAL PRIMARY KEY,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    draft_type VARCHAR(60) NOT NULL,
    recipient_email VARCHAR(255) NOT NULL,
    subject VARCHAR(300) NOT NULL,
    body TEXT NOT NULL,
    status VARCHAR(50) DEFAULT 'pending_approval',
    recruiter_approved BOOLEAN DEFAULT FALSE,
    approved_by VARCHAR(120),
    approved_at TIMESTAMPTZ,
    sent_at TIMESTAMPTZ,
    delivery_metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    application_id INTEGER,
    actor VARCHAR(100) NOT NULL,
    action VARCHAR(120) NOT NULL,
    details JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
