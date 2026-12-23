import asyncio

from leavenowbot.model import Trip
from leavenowbot.store import Store


def test_trips_survive_reopening_the_database(tmp_path):
    path = str(tmp_path / "trips.sqlite3")
    trip = Trip(123, phase="tracking", alert_level=1, origin_lat=51.5, leave_at=1.5)

    async def run():
        store = Store(path)
        await store.save(Trip(123))
        await store.save(trip)
        await store.save(Trip(456))
        await store.delete(456)
        store.close()
        reopened = Store(path)
        assert await reopened.get(123) == trip
        assert await reopened.get(456) is None
        assert await reopened.chat_ids() == [123]

    asyncio.run(run())
