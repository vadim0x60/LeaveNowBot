# Amp Box deployment

The bot runs on a personal [Amp Box](https://ampcode.com/docs/boxes). It uses Google Cloud only for the Routes API.

To update an existing deployment, check the Box, deployment name and branch in [`.amp/box-deploy.json`](../.amp/box-deploy.json). Push your changes to that branch and run `amp boxes deploy` from the checkout in an orb. To switch to a different pushed branch, run `amp boxes deploy --branch BRANCH` instead. Pushing alone does not deploy the bot.

## Set the project secrets

The project copy lets agents in development orbs use the live APIs. A personal Box does not inherit it. Use Amp's masked prompts or **Secrets & Env Vars** for the LeaveNowBot project. Keep values out of Git and chat.

| Name | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | The bot token from [BotFather](https://t.me/BotFather). |
| `TELEGRAM_WEBHOOK_SECRET` | A random URL-safe token. Ask Amp to generate it from 32 random bytes. |
| `ALLOWED_USER_IDS` | Your numeric Telegram user ID. Separate multiple IDs with commas. |
| `GOOGLE_MAPS_API_KEY` | A server key restricted to the Routes API. |

In the key's Google Cloud project, check [billing](https://console.cloud.google.com/projectselector/billing), [enable Routes API](https://console.cloud.google.com/apis/library/routes.googleapis.com) and [permit it on the key](https://console.cloud.google.com/google/maps-apis/credentials). Selecting the API on the key does not enable the service. Browser referrer restrictions won't work for this server.

## Set up a new deployment

Push the branch with [`.amp/box.yaml`](../.amp/box.yaml) first. From that branch in an orb, override the saved target with your own Box and branch. Replace `alice/workbench` with your Box in all commands below.

```sh
amp boxes deploy --on alice/workbench --name leavenowbot --branch "$(git branch --show-current)" --private
```

The first attempt creates the deployment but the service cannot start without its secrets. Check `amp boxes deployments alice/workbench` for `leavenowbot`. Ask Amp to set the same four secrets on that deployment. To override `Europe/London`, set `BOT_TIMEZONE` as a deployment environment variable.

If you set secrets from your own machine, include **both** scope flags. Omitting `--deployment` gives other apps on the Box the same credentials. For example, with the key in a local file outside the repository:

```sh
amp secrets set GOOGLE_MAPS_API_KEY --secret --box alice/workbench --deployment leavenowbot --data-file /path/to/key
```

Repeat the deploy command and check that the status is `ready`. Amp updates `.amp/box-deploy.json`; commit it only to the branch you want to deploy to this Box. Amp sets `PORT` and `AMP_DEPLOYMENT_DATA_DIRECTORY` at runtime. SQLite lives in that directory and survives redeploys.

## Connect Telegram only when ready

Telegram cannot sign in to a private deployment. To go live, run `amp boxes deploy --public` from the same checkout with the single saved target. Set `URL` to the `url` in the result. Check that the service is healthy and rejects requests without Telegram's secret:

```sh
curl -fsS "${URL%/}/healthz"                                   # ok
curl -sS -o /dev/null -w '%{http_code}\n' -d '{}' "${URL%/}/telegram"  # 403
```

Register the webhook from the orb. This command reads the deployment's credentials:

```sh
amp boxes exec alice/workbench --deployment leavenowbot --as-app -- ./build/python/bin/python3 -IB -m leavenowbot.register_webhook
```

This replaces the bot's single webhook, preserves pending updates and checks the registered URL. Send `/start` in a private chat from an allowed account. Test a destination, arrival time and live location to verify routing separately.

## Rotate credentials in both places

Update the secret in the Amp project and on the Box deployment. Run `amp orb restart-processes` in an existing development orb and redeploy the bot. Repeat webhook registration if the bot token, webhook secret or deployment URL changed. Ordinary app startup never registers a webhook.
