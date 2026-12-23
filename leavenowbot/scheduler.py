import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

from leavenowbot.model import Trip

LOG = logging.getLogger(__name__)
RETRY_SECONDS = 30


def next_check_at(trip: Trip, now: float) -> float | None:
    if trip.phase != "tracking":
        return None
    if now >= trip.deadline:
        return now
    if trip.origin_lat is None:
        return min(trip.deadline, now + 29 * 86400)
    if not trip.stale(now):
        return min(trip.deadline, now + 30)

    candidates = [trip.deadline, now + 29 * 86400]
    if trip.leave_at is not None:
        if trip.alert_level < 1 and trip.leave_at - 900 > now:
            candidates.append(trip.leave_at - 900)
        if trip.alert_level < 2 and trip.leave_at > now:
            candidates.append(trip.leave_at)
        elif trip.alert_level < 2:
            candidates.append(now)
    return min(candidates)


class Scheduler:
    """Runs each chat's next check in this process.

    Due times are kept in memory only. On startup every saved trip is checked once,
    which delivers alerts that fell due while the process was down.
    """

    def __init__(self, store, tick: Callable[[int], Awaitable[None]]):
        self.store, self.tick = store, tick
        self.due: dict[int, float] = {}
        self.wakeup = asyncio.Event()

    async def schedule(self, chat_id: int, now: float | None = None) -> None:
        """Replace the chat's pending check with one derived from its saved trip."""
        now = time.time() if now is None else now
        trip = await self.store.get(chat_id)
        check_at = next_check_at(trip, now) if trip else None
        if check_at is None:
            self.due.pop(chat_id, None)
        else:
            self.due[chat_id] = check_at
        self.wakeup.set()

    async def run(self) -> None:
        for chat_id in await self.store.chat_ids():
            self.due[chat_id] = 0
        while True:
            for chat_id, at in list(self.due.items()):
                if at > time.time():
                    continue
                try:
                    await self.tick(chat_id)
                    await self.schedule(chat_id)
                except Exception as error:
                    # Details may include tokens or locations; log the type only.
                    LOG.warning("Check failed (%s); retrying", type(error).__name__)
                    self.due[chat_id] = time.time() + RETRY_SECONDS
            self.wakeup.clear()
            delay = min(self.due.values(), default=time.time() + 3600) - time.time()
            try:
                await asyncio.wait_for(self.wakeup.wait(), max(delay, 0))
            except TimeoutError:
                pass
