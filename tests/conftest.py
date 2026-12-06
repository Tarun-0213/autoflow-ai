"""Shared pytest fixtures for AutoFlow AI tests."""

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def test_client(tmp_path_factory):
    """Create an isolated FastAPI TestClient backed by a temporary SQLite DB."""
    tmp_dir: Path = tmp_path_factory.mktemp("autoflow_test")
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp_dir / 'test_autoflow.db'}"
    os.environ["UPLOAD_DIR"] = str(tmp_dir / "resumes")
    os.environ["USE_LOCAL_TRANSFORMER"] = "false"
    os.environ["LLM_PROVIDER"] = "none"
    os.environ["N8N_WEBHOOK_SECRET"] = "test-secret"

    from app.config import get_settings

    get_settings.cache_clear()

    from app.database import init_db
    from app.main import app

    init_db()
    with TestClient(app) as client:
        yield client
