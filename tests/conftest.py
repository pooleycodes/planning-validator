from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from planning_validator.main import app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Mocked FastAPI app
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as client:
        yield client


@pytest.fixture
def sample_csv() -> bytes:
    return (FIXTURES / "conservation-area-sample.csv").read_bytes()
