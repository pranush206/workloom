"""Test fixtures. Runs against a real Postgres database (workloom_test by default) — not SQLite —
because the schema genuinely depends on Postgres features (pgvector, JSONB, native enums) that a
lighter substitute would silently fail to exercise.

These tests do not require Ollama (or any AI provider) to be running — they cover auth, RBAC,
deterministic workflow logic (approval routing, idempotency), and document-access filtering, all of
which are plain backend logic. Retrieval/generation correctness was verified live against a running
Ollama instance in this delivery (see README) rather than mocked here, since a mocked LLM response
would not actually test anything about grounding or citation correctness.

WorkLoom is single-org-per-deployment, so /api/auth/setup can only succeed once per database — the
`setup_org` fixture below calls it exactly once per test session (via the real endpoint, so setup
itself is genuinely tested) and every other test builds on that one organization.
"""

import asyncio
import os
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://workloom:workloom@localhost:5432/workloom_test"
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/1")

from alembic import command  # noqa: E402
from alembic.config import Config as AlembicConfig  # noqa: E402

import app.db as app_db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.main import app  # noqa: E402

settings = get_settings()

# Rate limits exist to defend against abuse from a single real client, not to throttle a test suite
# that legitimately logs in many times in a few seconds from one process. Disabled only here.
limiter.enabled = False

# app/db.py creates its engine once at import time, bound to whatever event loop exists then.
# pytest-asyncio gives each test function its own event loop, so the app's pooled connections
# (opened under one loop) get reused from a different one on the next test -> asyncpg raises
# "attached to a different loop". NullPool opens a fresh connection per checkout instead of
# pooling, which sidesteps the problem entirely for tests; production keeps the pooled engine.
app_db.engine = create_async_engine(settings.database_url, poolclass=NullPool)
app_db.SessionLocal = async_sessionmaker(app_db.engine, expire_on_commit=False, class_=AsyncSession)


def _admin_db_url() -> str:
    return settings.database_url.rsplit("/", 1)[0] + "/postgres"


@pytest.fixture(scope="session", autouse=True)
def _test_database():
    async def _run():
        admin_engine = create_async_engine(_admin_db_url(), isolation_level="AUTOCOMMIT", poolclass=NullPool)
        db_name = settings.database_url.rsplit("/", 1)[1]
        async with admin_engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)'))
            await conn.execute(text(f'CREATE DATABASE "{db_name}"'))
        await admin_engine.dispose()

    asyncio.run(_run())

    alembic_cfg = AlembicConfig(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(alembic_cfg, "head")
    yield


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with SessionLocal() as session:
        yield session
    await engine.dispose()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture(scope="session")
async def setup_org():
    """Runs the real setup flow exactly once for the whole test session. Returns the admin's
    credentials and ids so other tests can log in as admin or build additional fixtures on top."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        password = "setup-admin-password-1"
        response = await ac.post(
            "/api/auth/setup",
            json={
                "organization_name": "WorkLoom Test Co",
                "admin_full_name": "Test Admin",
                "admin_email": "admin@workloom-fixtures.com",
                "admin_password": password,
            },
        )
        assert response.status_code == 200, response.text
        user = response.json()["user"]

    return {
        "org_id": None,  # fetched lazily by tests that need it, via db_session
        "admin_id": user["id"],
        "admin_email": "admin@workloom-fixtures.com",
        "admin_password": password,
    }


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@workloom-fixtures.com"
