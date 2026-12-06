import os
import tempfile
import uuid

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Подменяем путь к БД ДО импорта приложения
_tmp_db = os.path.join(
    tempfile.gettempdir(), f"blog_test_{uuid.uuid4().hex}.db"
)
import app.db as db_module

db_module.DB_PATH = _tmp_db

from app import db, events  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture(autouse=True)
async def prepare_db():
    """Перед каждым тестом — чистые таблицы и пустые очереди событий."""
    events._queues.clear()
    await db.create_tables()
    await db.reset_db()
    yield
    events._queues.clear()
    await db.reset_db()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        async with app.router.lifespan_context(app):
            yield ac


async def gql(client: AsyncClient, query: str, variables: dict | None = None):
    resp = await client.post(
        "/graphql", json={"query": query, "variables": variables or {}}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()
