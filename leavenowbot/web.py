import asyncio
import hmac
import logging
import os
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application

from leavenowbot.app import Bot, add_handlers
from leavenowbot.routes import GoogleRoutes
from leavenowbot.scheduler import Scheduler
from leavenowbot.store import Store

LOG = logging.getLogger(__name__)
UPDATE_FAILED = ContextVar("update_failed", default=False)


@dataclass(frozen=True)
class Config:
    token: str
    maps_key: str
    webhook_secret: str
    allowed: set[int]
    timezone: ZoneInfo
    database: str

    @classmethod
    def from_env(cls) -> "Config":
        values = {
            name: os.environ.get(name, "").strip()
            for name in (
                "TELEGRAM_BOT_TOKEN",
                "GOOGLE_MAPS_API_KEY",
                "TELEGRAM_WEBHOOK_SECRET",
                "AMP_DEPLOYMENT_DATA_DIRECTORY",
            )
        }
        try:
            allowed = {int(value.strip()) for value in os.environ["ALLOWED_USER_IDS"].split(",")}
            if not allowed or any(value <= 0 for value in allowed):
                raise ValueError
        except (KeyError, ValueError):
            raise RuntimeError(
                "Set ALLOWED_USER_IDS to comma-separated positive Telegram user IDs."
            ) from None
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")
        return cls(
            token=values["TELEGRAM_BOT_TOKEN"],
            maps_key=values["GOOGLE_MAPS_API_KEY"],
            webhook_secret=values["TELEGRAM_WEBHOOK_SECRET"],
            allowed=allowed,
            timezone=ZoneInfo(os.environ.get("BOT_TIMEZONE", "Europe/London")),
            database=os.path.join(values["AMP_DEPLOYMENT_DATA_DIRECTORY"], "leavenowbot.sqlite3"),
        )


def create_app(config: Config | None = None, *, store=None, routes=None) -> Starlette:
    config = config or Config.from_env()
    http = httpx.AsyncClient(timeout=20)
    store = store or Store(config.database)
    routes = routes or GoogleRoutes(config.maps_key, http)
    bot = Bot(store, routes, config.allowed, config.timezone)
    telegram = Application.builder().token(config.token).build()
    add_handlers(telegram, bot)
    scheduler = Scheduler(store, lambda chat_id: bot.tick(telegram.bot, chat_id))

    async def error_handler(update, context):
        LOG.warning("Update failed (%s); sensitive details omitted", type(context.error).__name__)
        UPDATE_FAILED.set(True)

    telegram.add_error_handler(error_handler)

    @asynccontextmanager
    async def lifespan(app):
        try:
            async with http, telegram:
                await telegram.start()
                checks = asyncio.create_task(scheduler.run())
                try:
                    yield
                finally:
                    checks.cancel()
                    with suppress(asyncio.CancelledError):
                        await checks
                    await telegram.stop()
        except TelegramError as error:
            # Telegram includes a rejected token in its exception message.
            raise RuntimeError(f"Telegram failed ({type(error).__name__}).") from None
        finally:
            if isinstance(store, Store):
                store.close()

    async def health(request: Request) -> Response:
        return PlainTextResponse("ok")

    async def webhook(request: Request) -> Response:
        supplied = request.headers.get("x-telegram-bot-api-secret-token", "")
        if not hmac.compare_digest(supplied.encode(), config.webhook_secret.encode()):
            return PlainTextResponse("forbidden", status_code=403)
        try:
            update = Update.de_json(await request.json(), telegram.bot)
        except (TypeError, ValueError):
            return PlainTextResponse("invalid update", status_code=400)
        error_token = UPDATE_FAILED.set(False)
        try:
            await telegram.process_update(update)
            if UPDATE_FAILED.get():
                return Response(status_code=500)
        finally:
            UPDATE_FAILED.reset(error_token)
        if bot.authorized(update):
            await scheduler.schedule(update.effective_chat.id)
        return Response(status_code=204)

    app = Starlette(
        routes=[
            Route("/healthz", health, methods=["GET"]),
            Route("/telegram", webhook, methods=["POST"]),
        ],
        lifespan=lifespan,
    )
    app.state.bot = bot
    app.state.telegram = telegram
    app.state.scheduler = scheduler
    return app


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    # HTTP client logs include Telegram tokens in URL paths.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(create_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))


if __name__ == "__main__":
    main()
