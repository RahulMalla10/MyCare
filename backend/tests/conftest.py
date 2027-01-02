from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import Session as SessionModel, User
from app.core.config import Settings
from app.core.db import Base, get_db
from app.main import app


@pytest.fixture
def test_context(tmp_path) -> Iterator[tuple[TestClient, Session]]:
    db_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    test_settings = Settings(
        database_url=f"sqlite:///{db_path}",
        allow_multiple_accounts=False,
        allowed_hosts="testserver",
        allowed_origins="http://testserver",
        document_storage_dir=tmp_path / "documents",
        assistant_auto_start=False,
    )

    app.state.settings = test_settings
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[Settings] = lambda: test_settings
    from app.core.config import get_settings
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as client:
        db = TestingSession()
        try:
            yield client, db
        finally:
            db.close()
            engine.dispose()
            app.dependency_overrides.clear()
            del app.state.settings
