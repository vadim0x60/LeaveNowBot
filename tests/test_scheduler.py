import asyncio
import time

from leavenowbot.model import Trip
from leavenowbot.scheduler import Scheduler, next_check_at


def tracking(now, **values):
    return Trip(
        1,
        phase="tracking",
        deadline=now + 7200,
        origin_lat=51.5,
        origin_lon=-0.1,
        location_at=now,
        live_until=now + 3600,
        **values,
    )


def test_next_check_keeps_fresh_tracking_active_then_sleeps_when_stale():
    now = 1_000_000
    trip = tracking(now)
    assert next_check_at(trip, now) == now + 30
    trip.location_at = now - 301
    trip.live_until = now - 1
    trip.leave_at = now + 1800
    assert next_check_at(trip, now) == now + 900
    trip.alert_level = 1
    assert next_check_at(trip, now) == now + 1800


def test_next_check_waits_for_webhook_or_deadline_without_location():
    now = 1_000_000
    trip = tracking(now)
    trip.origin_lat = trip.origin_lon = None
    assert next_check_at(trip, now) == trip.deadline
    trip.phase = "time"
    assert next_check_at(trip, now) is None


class MemoryStore:
    def __init__(self, *trips):
        self.data = {trip.chat_id: trip for trip in trips}

    async def get(self, chat_id):
        return self.data.get(chat_id)

    async def chat_ids(self):
        return list(self.data)


def run_until(scheduler, condition):
    async def run():
        task = asyncio.create_task(scheduler.run())
        for _ in range(200):
            await asyncio.sleep(0.01)
            if condition():
                break
        task.cancel()

    asyncio.run(run())


def test_startup_checks_every_saved_trip_then_follows_next_check_at():
    now = time.time()
    active, waiting = tracking(now), Trip(2, phase="time")
    ticks = []

    async def tick(chat_id):
        ticks.append(chat_id)

    scheduler = Scheduler(MemoryStore(active, waiting), tick)
    run_until(scheduler, lambda: len(ticks) == 2)

    assert sorted(ticks) == [1, 2]
    # The fresh trip waits 30 seconds; the trip without a deadline is not scheduled.
    assert set(scheduler.due) == {1}
    assert 25 < scheduler.due[1] - now <= 31


def test_failed_check_is_retried_later_and_others_still_run():
    now = time.time()
    store = MemoryStore(tracking(now), Trip(**{**tracking(now).to_dict(), "chat_id": 3}))
    ticks = []

    async def tick(chat_id):
        ticks.append(chat_id)
        if chat_id == 1:
            raise RuntimeError("telegram down")

    scheduler = Scheduler(store, tick)
    run_until(scheduler, lambda: len(ticks) == 2)

    assert sorted(ticks) == [1, 3]
    assert scheduler.due[1] - now >= 29


def test_update_replaces_pending_check_and_wakes_the_loop():
    now = time.time()
    trip = tracking(now)
    trip.phase = "time"
    store = MemoryStore(trip)
    ticks = []

    async def tick(chat_id):
        ticks.append(chat_id)
        # Like Bot.refresh, a check at the deadline ends the trip.
        if trip.phase == "tracking" and time.time() >= trip.deadline:
            store.data.pop(chat_id)

    scheduler = Scheduler(store, tick)

    async def run():
        task = asyncio.create_task(scheduler.run())
        await asyncio.sleep(0.05)
        assert ticks == [1] and scheduler.due == {}
        # Deadline already passed: the new check is due now, not in an hour.
        trip.phase, trip.deadline = "tracking", time.time() - 1
        await scheduler.schedule(1)
        await asyncio.sleep(0.05)
        task.cancel()

    asyncio.run(run())
    assert ticks == [1, 1]
