import asyncio
import time
import traceback
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
import pytest
from telegram import Bot
from telegram.error import InvalidToken

from leavenowbot.model import Trip
from leavenowbot.web import Config, create_app


class MemoryStore:
    def __init__(self, trip=None):
        self.data = {trip.chat_id: trip} if trip else {}

    async def get(self, chat_id):
        trip = self.data.get(chat_id)
        return Trip(**trip.to_dict()) if trip else None

    async def save(self, trip):
        self.data[trip.chat_id] = Trip(**trip.to_dict())

    async def delete(self, chat_id):
        self.data.pop(chat_id, None)


def config():
    return Config(
        token="123:test-token",
        maps_key="maps-key",
        webhook_secret="telegram-secret",
        allowed={1},
        timezone=ZoneInfo("Europe/London"),
        database=":memory:",
    )


def update_payload():
    return {
        "update_id": 10,
        "message": {
            "message_id": 20,
            "date": int(time.time()),
            "chat": {"id": 1, "type": "private"},
            "from": {"id": 1, "is_bot": False, "first_name": "Test"},
            "photo": [
                {
                    "file_id": "file-id",
                    "file_unique_id": "unique-id",
                    "width": 1,
                    "height": 1,
                }
            ],
        },
    }


def rig(trip=None):
    store = MemoryStore(trip)
    app = create_app(config(), store=store, routes=SimpleNamespace(calculate=AsyncMock()))
    # ASGITransport does not run lifespan; no Telegram API call is needed by these requests.
    app.state.telegram._initialized = True
    return app, store


def test_rejected_telegram_token_stays_out_of_startup_traceback(monkeypatch):
    app = create_app(config())
    monkeypatch.setattr(Bot, "get_me", AsyncMock(side_effect=InvalidToken("rejected")))

    async def run():
        async with app.router.lifespan_context(app):
            pytest.fail("Started with a rejected token")

    with pytest.raises(RuntimeError, match="InvalidToken") as error:
        asyncio.run(run())
    assert config().token not in "".join(traceback.format_exception(error.value))


def test_failed_telegram_delivery_requests_retry_without_logging_the_token(monkeypatch, caplog):
    app, _ = rig()
    send = AsyncMock(side_effect=InvalidToken(config().token))
    monkeypatch.setattr(Bot, "send_message", send)
    pin = update_payload()
    del pin["message"]["photo"]
    pin["message"]["location"] = {"latitude": 51.5, "longitude": -0.12}

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="https://bot.example",
            headers={"X-Telegram-Bot-Api-Secret-Token": config().webhook_secret},
        ) as client:
            failed = await client.post("/telegram", json=pin)
            assert failed.status_code == 500
            assert config().token not in failed.text + caplog.text
            assert (await client.post("/telegram", json=update_payload())).status_code == 204

    asyncio.run(run())
    send.assert_awaited_once()


def test_webhook_requires_telegram_secret_and_schedules_active_trip():
    now = time.time()
    trip = Trip(1, phase="tracking", deadline=now + 3600)
    app, store = rig(trip)

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://bot.example") as client:
            denied = await client.post("/telegram", json=update_payload())
            assert app.state.scheduler.due == {}
            accepted = await client.post(
                "/telegram",
                json=update_payload(),
                headers={"X-Telegram-Bot-Api-Secret-Token": "telegram-secret"},
            )
        assert denied.status_code == 403
        assert accepted.status_code == 204

    asyncio.run(run())
    # No location yet, so the next check is the deadline.
    assert app.state.scheduler.due == {1: trip.deadline}


def test_task_endpoint_is_gone():
    app, _ = rig()

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://bot.example") as client:
            return await client.post("/tasks/check", json={"chat_id": 1, "token": "x"})

    assert asyncio.run(run()).status_code == 404
