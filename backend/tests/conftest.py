"""
CrimeScope — pytest configuration.

Points DATABASE_URL at a transient SQLite file so the repository layer /
API tests run without Docker infra. Postgres is exercised by the compose
smoke test (tests/smoke).

§25 note — why Base.metadata.create_all instead of Alembic:
  The migration chain is Postgres-dialect (JSONB columns, `'[]'::jsonb`
  server defaults, now()) and cannot run against SQLite. Schema parity
  is enforced by tests/test_alembic_parity.py, which AST-parses the
  migration chain and asserts every model table/column is produced by a
  create_table/add_column op. The DB file is deleted at session start so
  create_always builds a fresh schema — a stale file from a previous run
  would keep old rows and surface PK conflicts against the new
  raise-on-failure repositories.
"""

from __future__ import annotations

import os
import tempfile

import pytest

# Must be set before app.db.session builds its engine (lazy module import).
_TMP_DB = os.path.join(tempfile.gettempdir(), "crimescope_test.db")
test_environ = {
    "DATABASE_URL": f"sqlite+aiosqlite:///{_TMP_DB}",
    # Tests never reach a real AI service, whatever the developer's shell contains.
    "OPENROUTER_API_KEY": "",
    "JWT_SECRET": "test-secret-that-is-long-enough-for-hs256",
}
os.environ.update(test_environ)

# Fresh schema per session: no engine/connection exists yet at import time,
# so removal cannot race a pool. A leftover file from a previous run would
# collide with create_all and keep stale rows (PK conflicts).
if os.path.exists(_TMP_DB):
    os.remove(_TMP_DB)


def _use_unpooled_engine() -> None:
    """Tests and TestClient run in different event loops. A pooled connection used
    from both hangs, so every test session opens its own."""
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from app.db import session

    session.engine = create_async_engine(os.environ["DATABASE_URL"], poolclass=NullPool)
    session.SessionLocal.configure(bind=session.engine)


_use_unpooled_engine()


@pytest.fixture(scope="session", autouse=True)
def _setup_schema():
    """Create tables once per test session on the SQLite test DB."""
    import asyncio

    from app.core.passwords import hash_password
    from app.db.models import Base
    from app.db.repositories.users import create_user
    from app.db.session import engine

    async def _create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await create_user("admin", hash_password("test-admin-password"), is_admin=True)

    async def _dispose():
        await engine.dispose()

    asyncio.run(_create())
    yield
    asyncio.run(_dispose())


@pytest.fixture(autouse=True)
def redis(monkeypatch):
    """An in-memory Redis for every test. The async client is made per event loop,
    because TestClient runs the app in its own loop."""
    import asyncio

    import fakeredis

    from app.core.redis_client import RedisClient, get_redis

    server = fakeredis.FakeServer()
    clients: dict = {}

    def client(_self):
        loop = asyncio.get_running_loop()
        if loop not in clients:
            clients[loop] = fakeredis.FakeAsyncRedis(server=server, decode_responses=True)
        return clients[loop]

    async def nothing(_self):
        return None

    monkeypatch.setattr(RedisClient, "client", property(client, lambda _s, _v: None), raising=False)
    monkeypatch.setattr(RedisClient, "connect", nothing)
    monkeypatch.setattr(RedisClient, "disconnect", nothing)
    get_redis()
    return fakeredis.FakeRedis(server=server, decode_responses=True)


def now(coroutine):
    """Runs a coroutine from any test, also from one that is itself async."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


@pytest.fixture
def licence(monkeypatch, tmp_path):
    """Signs licences the way scripts/licence.py does, with a key made for the test."""
    import importlib.util
    from pathlib import Path

    from app.core import licence as app_licence
    from app.core.config import get_settings

    spec = importlib.util.spec_from_file_location(
        "seller", Path(__file__).parents[2] / "scripts" / "licence.py"
    )
    seller = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seller)
    private, public = tmp_path / "private.pem", tmp_path / "public.pem"
    seller.new_key(private, public)
    monkeypatch.setattr(app_licence, "PUBLIC_KEY_FILE", public)
    app_licence.read_licence.cache_clear()

    def use(plan="enterprise", people=10_000, days=30, key=None) -> str:
        key = key or seller.issue(private, "Example & Partners", plan, people, days)
        monkeypatch.setattr(get_settings(), "licence_key", key)
        return key

    yield use
    app_licence.read_licence.cache_clear()


@pytest.fixture
def model(monkeypatch):
    """Answers model calls. Set `model.reply` to a function (system, user) -> str or dict."""
    import json

    from app.core.config import get_settings
    from app.engine import llm

    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")

    class Model:
        def __init__(self):
            self.calls: list[tuple[str, object]] = []
            self.reply = lambda system, user: {}

    fake = Model()

    async def chat(system, user, **_kwargs):
        fake.calls.append((system, user))
        answer = fake.reply(system, user)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)

    monkeypatch.setattr(llm, "chat", chat)
    return fake
