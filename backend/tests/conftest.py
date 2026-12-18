from __future__ import annotations

import base64
import os
import secrets
import tempfile


def _test_db_url() -> str:
    """TEST_DATABASE_URL, else the configured DATABASE_URL with the database renamed to dop_test."""
    if os.environ.get("TEST_DATABASE_URL"):
        return os.environ["TEST_DATABASE_URL"]
    from app.core.config import Settings

    base = Settings().database_url
    head, _, tail = base.rpartition("/")
    query = tail.partition("?")[2]
    return f"{head}/dop_test" + (f"?{query}" if query else "")


def _ensure_database(url: str) -> None:
    import asyncio

    import asyncpg
    from sqlalchemy.engine import make_url

    u = make_url(url)
    kw = {"user": u.username, "password": u.password, "host": u.query.get("host") or u.host, "port": u.port}

    async def run() -> None:
        try:
            conn = await asyncpg.connect(database=u.database, **kw)
        except asyncpg.InvalidCatalogNameError:
            admin = await asyncpg.connect(database="postgres", **kw)
            await admin.execute(f'CREATE DATABASE "{u.database}"')
            await admin.close()
            return
        await conn.close()

    asyncio.run(run())


# Test settings must be in place before the app is imported.
os.environ["DATABASE_URL"] = _test_db_url()
_ensure_database(os.environ["DATABASE_URL"])
os.environ["ENVIRONMENT"] = "test"
os.environ["MASTER_KEY_B64"] = base64.b64encode(secrets.token_bytes(32)).decode()
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = tempfile.mkdtemp(prefix="dop-test-")
os.environ["AI_PROVIDER"] = "rules"
os.environ["BOOTSTRAP_ADMIN_EMAIL"] = ""

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.negotiation.agent import set_llm_override  # noqa: E402

TABLES = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))


@pytest.fixture(scope="session", autouse=True)
async def _schema():
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(autouse=True)
async def _clean():
    async with get_engine().begin() as conn:
        await conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    set_llm_override(None)
    yield
    set_llm_override(None)


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


class Actor:
    def __init__(self, client: AsyncClient, token: str, user: dict):
        self.c, self.token, self.user = client, token, user

    @property
    def h(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    async def get(self, url, **kw):
        return await self.c.get(url, headers=self.h, **kw)

    async def post(self, url, **kw):
        return await self.c.post(url, headers=self.h, **kw)

    async def put(self, url, **kw):
        return await self.c.put(url, headers=self.h, **kw)


async def register(client, email, name, *, owner=True, requester=False, org=None) -> Actor:
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct-horse-battery",
            "display_name": name,
            "organisation": org,
            "as_owner": owner,
            "as_requester": requester,
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    return Actor(client, body["access_token"], body["user"])


SECRET_SALARY = "2023: 61,250 at Contoso Payroll"


async def make_record(
    owner: Actor, *, title="Salary history", category="financial", publish=True, fields=None, summary_fields=None
) -> dict:
    fields = fields or {"entries": SECRET_SALARY, "currency": "GBP", "employer": "Contoso Ltd"}
    r = await owner.post("/api/v1/vault/records", json={"category": category, "label": title, "fields": fields})
    assert r.status_code == 201, r.text
    rec = r.json()
    sf = summary_fields or {"industry": "Software", "years": 5}
    r = await owner.put(
        f"/api/v1/vault/records/{rec['id']}/summary", json={"title": title, "country": "UK", "fields": sf}
    )
    assert r.status_code == 200, r.text
    if publish:
        r = await owner.post(f"/api/v1/vault/records/{rec['id']}/summary/publish")
        assert r.status_code == 200, r.text
    r = await owner.get(f"/api/v1/vault/records/{rec['id']}")
    return r.json()


@pytest.fixture
async def owner(client) -> Actor:
    a = await register(client, "alice@example.com", "Alice Smithson")
    r = await a.put(
        "/api/v1/me/limits",
        json={
            "min_price": 40,
            "target_price": 50,
            "allowed_purposes": ["research", "hiring"],
            "max_days": 30,
            "currency": "GBP",
        },
    )
    assert r.status_code == 200, r.text
    return a


@pytest.fixture
async def requester(client) -> Actor:
    return await register(client, "lab@example.com", "Lab Buyer", owner=False, requester=True, org="research company")
