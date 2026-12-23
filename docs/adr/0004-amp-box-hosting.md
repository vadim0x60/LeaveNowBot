# ADR 0004: Host on an Amp Box, keep Google Routes

Status: Accepted; supersedes [ADR 0002](0002-google-cloud-scale-to-zero.md) and [ADR 0003](0003-single-command-google-cloud-deployment.md)

## Context

The owner wants to host the bot on an Amp Box instead of Google Cloud. The Google Cloud deployment was never used, so there is no data, key, or webhook to migrate. A Box is an always-on virtual machine that runs each deployment as a restarting service. Each deployment gets a public HTTPS URL, its own secrets, and a data directory that survives redeploys.

ADR 0002 chose Cloud Run, Firestore, and Cloud Tasks because the bot is idle most of the time and a dedicated always-on host seemed wasteful. On a Box the process is always running, so these services are no longer needed. Firestore stood in for a persistent disk, Cloud Tasks for a timer that survives instance shutdown, and OIDC for authenticating those timer calls.

Google Routes was seen as the main obstacle to leaving Google Cloud. It is not tied to Google Cloud hosting: `GoogleRoutes` makes one HTTPS request authenticated by an `X-Goog-Api-Key` header, which works from any host. Using Routes still needs a Google Cloud project with billing enabled to own the key. That project must not run anything else.

## Decision

Keep Google Routes as the only routing provider. Enable the Routes API in a dedicated, billing-enabled Google Cloud project and restrict the key to that API. Set request quotas and a billing budget alert. A budget alert does not cap spending. Only restrict the key by source IP if both the Box and development orbs have stable outbound addresses.

Store `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `GOOGLE_MAPS_API_KEY` and `ALLOWED_USER_IDS` in the Amp project and on the bot's deployment on a personal Box. This lets agents in development orbs use the live APIs without giving other deployments on the Box the bot's credentials. The copies are independent. Rotate both and redeploy the bot when a value changes.

Run one Python process on the Box, configured in `.amp/box.yaml`. Telegram authenticates with its secret header on `/telegram`, and `/healthz` remains for deployment checks. Register the public webhook explicitly on the Box. Telegram allows one webhook per bot, so starting a development copy must never change where updates go.

Replace Firestore with SQLite in the deployment data directory, storing the same one row per chat. Replace Cloud Tasks with an in-process scheduler. After each check or Telegram update, it calls the existing `next_check_at` to set that chat's next check, which replaces any pending one. Due times live only in memory: on startup the scheduler checks every saved trip once, and `next_check_at` decides from there. One `asyncio.Lock` serializes update handling and checks, which replaces the Cloud Run limit of one concurrent request. Remove `/tasks/check`, OIDC verification, task tokens, and the Google Cloud client libraries.

Deploy with `amp boxes deploy`. Use uv to package Python and its dependencies in the release. Remove `deploy.sh`, `scripts/set_webhook.py`, and the Dockerfile once the Box deployment works, so there is one supported deployment path.

## Consequences

The bot runs as one process with a local database, with no queue, IAM, Secret Manager, or Firestore region choice. This is close to the shape of ADR 0001, with webhooks instead of long polling. Tests can drop the Firestore and Cloud Tasks fakes, and the timer logic becomes ordinary in-process code.

Hosting is no longer close to free at this usage. A Box is billed for every minute it runs. If the Box already hosts other deployments, the bot adds almost nothing. A dedicated Box costs much more than Cloud Run for about one hour of tracking a month; the Box's page under **Boxes** shows its projected monthly cost. A daily run window would cut the cost, but no alert can fire while the Box is stopped.

Development orbs use their own SQLite databases, but anyone who can run code in the project can act as the live bot, redirect its webhook and use its Routes quota. The separate registration command prevents accidental changes on startup. It cannot limit what a token holder can do.

Reliability depends on one machine. Box restarts, upgrades, and redeploys pause checks. On startup, the scheduler checks every saved trip, sends overdue alerts for active trips and ends trips past their arrival deadlines. Deleting the Box loses active trips.

Delivery semantics do not change. Telegram and SQLite cannot commit atomically, so a crash between sending a message and saving its alert level can still duplicate a notification.

## Alternatives considered

We considered Transitous (MOTIS), TfL Journey Planner, and a self-hosted OpenTripPlanner as replacements for Google Routes. Transitous needs no key but has patchier coverage and real-time data, and promises no uptime. It remains a candidate fallback. TfL covers only London. OpenTripPlanner requires timetable data for each region and a large-memory host. We also considered long polling, which needs no public endpoint. We rejected it because the deployment must listen on a port anyway and the webhook code already exists.
