import asyncio
import json
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

import httpx
import pytest

from leavenowbot import register_webhook
from leavenowbot.web import Config

REQUIRED = {
    "TELEGRAM_BOT_TOKEN": "123:test-token",
    "GOOGLE_MAPS_API_KEY": "maps-key",
    "TELEGRAM_WEBHOOK_SECRET": "webhook-secret",
    "ALLOWED_USER_IDS": "1,2",
    "AMP_DEPLOYMENT_DATA_DIRECTORY": "/srv/data",
}


def set_required(monkeypatch):
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize("ids", ["", "alice", "0", "-1", "1,"])
def test_config_requires_valid_allowlist(monkeypatch, ids):
    set_required(monkeypatch)
    monkeypatch.setenv("ALLOWED_USER_IDS", ids)
    with pytest.raises(RuntimeError, match="ALLOWED_USER_IDS"):
        Config.from_env()


@pytest.mark.parametrize("missing", [name for name in REQUIRED if name != "ALLOWED_USER_IDS"])
def test_config_requires_runtime_values(monkeypatch, missing):
    set_required(monkeypatch)
    monkeypatch.delenv(missing)
    with pytest.raises(RuntimeError, match=missing):
        Config.from_env()


def test_config_reads_runtime(monkeypatch):
    set_required(monkeypatch)
    config = Config.from_env()
    assert config.allowed == {1, 2}
    assert config.timezone == ZoneInfo("Europe/London")
    assert config.database == "/srv/data/leavenowbot.sqlite3"


def test_webhook_registration_needs_a_deployment_and_preserves_updates(monkeypatch):
    set_required(monkeypatch)
    monkeypatch.delenv("AMP_DEPLOYMENT_URL", raising=False)
    calls = {}

    async def send(client, request, **kwargs):
        method = request.url.path.rsplit("/", 1)[1]
        calls[method] = parse_qs(request.content.decode())
        results = {
            "getMe": {"id": 123, "is_bot": True, "first_name": "Bot"},
            "setWebhook": True,
            "getWebhookInfo": {
                "url": "https://bot.example/telegram",
                "has_custom_certificate": False,
                "pending_update_count": 2,
            },
        }
        return httpx.Response(200, json={"ok": True, "result": results[method]})

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with pytest.raises(SystemExit, match="Box deployment"):
        asyncio.run(register_webhook.main())
    assert not calls

    monkeypatch.setenv("AMP_DEPLOYMENT_URL", "https://bot.example/")
    asyncio.run(register_webhook.main())
    registration = calls["setWebhook"]
    assert registration["url"] == ["https://bot.example/telegram"]
    assert registration["secret_token"] == [REQUIRED["TELEGRAM_WEBHOOK_SECRET"]]
    assert set(json.loads(registration["allowed_updates"][0])) == {"message", "edited_message"}
    assert registration["drop_pending_updates"] == ["false"]
    assert "getWebhookInfo" in calls
