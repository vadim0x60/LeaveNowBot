# LeaveNowBot

A personal Telegram bot that tells you when to stop wandering and leave for a destination by public transport. It uses Google Routes for transit estimates and keeps trips in SQLite on an Amp Box.

## Use it

1. Send a destination pin using Telegram’s Location attachment (a venue also works).
2. Send the time to be there, such as `18:30`.
3. Share your live location in the same private chat.

`18:30` means today in `Europe/London` by default. For another day, send `2026-10-01 18:30`; when travelling, you can supply an explicit offset, such as `2026-10-01T18:30+02:00`. The bot confirms the date and timezone. Past times are rejected rather than silently treated as tomorrow. Clock-change ambiguities require an explicit offset.

The bot maintains one status message with the journey, scheduled arrival, leave-by time, and estimated wandering budget. It sends separate notifications when 15 minutes or fewer remain and at **LEAVE NOW**. Each alert level is sent once per trip, even if the route later improves.

- `/trip`: start over with a new destination pin and time.
- `/status`: refresh the existing status message.
- `/cancel`: stop tracking and delete the saved trip and location.
- `/help` or `/start`: instructions.

## Deploy to a personal Amp Box

Follow the [Box setup guide](docs/deployment.md) to configure Telegram and Google Routes. Project orbs and the Box deployment use separate copies of the same credentials. Anyone who can run code in the project can act as the bot.

The Box runs one Python process. It handles Telegram messages, live-location edits and scheduled checks one at a time. On restart it checks each saved trip and rebuilds the schedule. Starting a development copy does not register a Telegram webhook or share the Box's database.

## How estimates behave

The bot queries Google Routes for transit routes arriving by the deadline. Departure is the first boarding time minus the walk to the stop; arrival includes the walk from the final stop. The bot chooses the latest departure among returned routes that meet the deadline. Walking-only routes are supported.

Routes refresh after 200 metres of movement, otherwise every five minutes, or every minute within 30 minutes of departure. Requests are at least 30 seconds apart. While location is fresh, checks run every 30 seconds. If location sharing expires, stops, or sends no update for five minutes, the bot warns you and suspends route requests. Cached departure alerts still fire and are labelled as based on the last successful estimate.

The bot retains one active trip per allowed chat, including the latest coordinates, route estimate, message ID and alert state. It does not retain location history. `/cancel` and deadline expiry delete the row. Deletion does not remove Telegram messages, data sent to Google or provider logs.

Background app restrictions, Telegram delivery, transit coverage and schedule changes can affect results. A stopped Box cannot send alerts. A crash after Telegram accepts a message and before SQLite records it can duplicate a notification.

## Develop and verify

```sh
uv sync --locked
uv run pytest -q
uv run ruff check
uv run ruff format --check
```

Tests use temporary databases and fakes. They do not call Telegram or Google Routes. Before relying on the bot, test a real phone by setting a nearby destination, sharing live location, backgrounding Telegram and walking for five minutes.

Architecture decisions: [ADR 0001](docs/adr/0001-telegram-transit-bot.md), [ADR 0002](docs/adr/0002-google-cloud-scale-to-zero.md), [ADR 0003](docs/adr/0003-single-command-google-cloud-deployment.md) and [ADR 0004](docs/adr/0004-amp-box-hosting.md).
