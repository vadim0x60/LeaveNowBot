# Amp Box deployment

Use a named deployment on a personal [Amp Box](https://ampcode.com/docs/boxes). The bot needs Google Cloud only for the Routes API. Do not run the old `deploy.sh`: it provisions Cloud Run and can change Telegram's webhook.

## Set the project secrets

The project copy lets agents in development orbs use the live APIs. A personal Box does not inherit it. Use Amp's masked prompts or **Secrets & Env Vars** for the LeaveNowBot project. Keep values out of Git and chat.

| Name | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | The bot token from [BotFather](https://t.me/BotFather). |
| `TELEGRAM_WEBHOOK_SECRET` | A random URL-safe token. Ask Amp to generate it from 32 random bytes. |
| `ALLOWED_USER_IDS` | Your numeric Telegram user ID. Separate multiple IDs with commas. |
| `GOOGLE_MAPS_API_KEY` | A server key restricted to the Routes API. |

In the key's Google Cloud project, check [billing](https://console.cloud.google.com/projectselector/billing), [enable Routes API](https://console.cloud.google.com/apis/library/routes.googleapis.com) and [permit it on the key](https://console.cloud.google.com/google/maps-apis/credentials). Selecting the API on the key does not enable the service. Browser referrer restrictions won't work for this server.

## Give the deployment its own copy

Push the branch with [`.amp/box.yaml`](../.amp/box.yaml) first. From the checkout in an orb, replace `alice/workbench` with your personal Box. Add `--branch BRANCH` for a non-default branch.

```sh
amp boxes deploy --on alice/workbench --name leavenowbot --private
```

The first attempt creates the deployment but the service cannot start without its secrets. Check `amp boxes deployments alice/workbench` for `leavenowbot`. Ask Amp to set the four secrets on the `leavenowbot` deployment on `alice/workbench`. With `amp secrets set` on your own machine, always include both `--box alice/workbench` and `--deployment leavenowbot`. Omitting the deployment would give other apps the same secrets.

Repeat the deploy command and check that the status is `ready`. Amp saves the target in `.amp/box-deploy.json` and sets `PORT` and `AMP_DEPLOYMENT_DATA_DIRECTORY` at runtime. SQLite lives in that directory and survives redeploys. Set `BOT_TIMEZONE` only to override `Europe/London`.

## Connect Telegram only when ready

Telegram cannot sign in to a private deployment. To go live, run `amp boxes deploy --public` from the same checkout with the single saved target. Use the `url` in the result to check that `/healthz` returns `ok` and that `POST /telegram` without a secret returns 403.

Run this from the orb. It uses the Python interpreter packaged in the release and reads the deployment's credentials:

```sh
amp boxes exec alice/workbench --deployment leavenowbot --as-app -- ./build/python/bin/python3 -IB -m leavenowbot.register_webhook
```

This replaces the bot's single webhook, preserves pending updates and checks the registered URL. Send `/start` in a private chat from an allowed account. Test a destination, arrival time and live location to verify routing separately.

## Rotate credentials in both places

Update both copies, run `amp orb restart-processes` in an existing development orb and redeploy the Box. Repeat webhook registration if the bot token, webhook secret or deployment URL changed. Ordinary app startup never registers a webhook.
