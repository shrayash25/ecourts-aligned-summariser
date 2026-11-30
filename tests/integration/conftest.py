"""Integration tests run against TEST_DATABASE_URL (default: the docker compose Postgres).
The database is dropped and re-created once per test session, and emptied before each test."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from ecourts_rag.config import get_settings
from ecourts_rag.etl.embedder import HashingEmbedder
from ecourts_rag.store.migrate import upgrade

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = make_url(get_settings().test_database_url)
    assert url.database and url.database.endswith("_test"), "refusing to reset a non-test DB"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        c.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    rendered = url.render_as_string(hide_password=False)
    upgrade(rendered)
    eng = create_engine(rendered)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def _empty_tables(engine: Engine) -> None:
    with engine.begin() as c:
        c.execute(text("TRUNCATE cases, chat_sessions, audit_log, llm_cache CASCADE"))


@pytest.fixture
def embedder() -> HashingEmbedder:
    return HashingEmbedder()
