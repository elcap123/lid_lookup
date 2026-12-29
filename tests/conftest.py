from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app import create_app

TEST_SECRET_KEY = "test-secret-key-32-characters!!x"


@pytest.fixture()
def fixture_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture()
def app(tmp_path: Path, fixture_dir: Path, monkeypatch: pytest.MonkeyPatch):
    csv_path = tmp_path / "iodine.csv"
    shutil.copyfile(fixture_dir / "iodine_small.csv", csv_path)
    db_path = tmp_path / "test.db"

    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "0")
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)

    app = create_app(csv_path=str(csv_path), db_path=str(db_path))
    app.config.update(TESTING=True)
    return app


@pytest.fixture()
def client(app):
    return app.test_client()
