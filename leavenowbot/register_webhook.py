"""Point Telegram at this deployment only when the operator explicitly requests it."""

import asyncio
import os

from telegram import Bot
from telegram.error import TelegramError

from leavenowbot.web import Config


async def main() -> None:
    base = os.environ.get("AMP_DEPLOYMENT_URL")
    if not base:
        raise SystemExit("Run this command on the Box deployment.")
    config = Config.from_env()
    url = base.rstrip("/") + "/telegram"
    try:
        async with Bot(config.token) as bot:
            await bot.set_webhook(
                url=url,
                secret_token=config.webhook_secret,
                allowed_updates=["message", "edited_message"],
                max_connections=1,
                drop_pending_updates=False,
            )
            if (await bot.get_webhook_info()).url != url:
                raise SystemExit("Telegram reports a different webhook URL.")
    except TelegramError as error:
        raise SystemExit(f"Webhook registration failed ({type(error).__name__}).") from None
    print("Telegram webhook registered and verified.")


if __name__ == "__main__":
    asyncio.run(main())
