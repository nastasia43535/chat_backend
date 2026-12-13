import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app

TEST_DB = "sqlite+aiosqlite:///./test.db"
engine = create_async_engine(TEST_DB)
TestingSession = async_sessionmaker(engine, expire_on_commit=False)


async def override_db():
    async with TestingSession() as session:
        yield session


app.dependency_overrides[get_db] = override_db


@pytest.fixture(autouse=True)
async def prepare_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


async def test_register_and_session():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/auth/register", json={"email": "a@a.ru", "password": "123456"})
        assert r.status_code == 200
        token = r.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        r = await ac.post("/chat/session", headers=headers)
        assert r.status_code == 200
        assert "id" in r.json()


async def test_send_message_saves_both():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/auth/register", json={"email": "b@b.ru", "password": "123456"})
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        sid = (await ac.post("/chat/session", headers=headers)).json()["id"]
        r = await ac.post(
            "/chat/message",
            json={"session_id": sid, "text": "доставка"},
            headers=headers,
        )
        assert r.status_code == 200
        assert r.json()["sender"] == "bot"
        hist = (await ac.get(f"/chat/history/{sid}", headers=headers)).json()
        assert len(hist) == 2
        assert hist[0]["sender"] == "user"
        assert hist[1]["sender"] == "bot"


async def test_empty_message_rejected():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/auth/register", json={"email": "c@c.ru", "password": "123456"})
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        sid = (await ac.post("/chat/session", headers=headers)).json()["id"]
        r = await ac.post(
            "/chat/message",
            json={"session_id": sid, "text": ""},
            headers=headers,
        )
        assert r.status_code == 422