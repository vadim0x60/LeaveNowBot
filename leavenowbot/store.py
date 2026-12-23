import json
import sqlite3

from leavenowbot.model import Trip


class Store:
    """SQLite trip storage: one JSON row per chat.

    Bot.lock serializes every read/change/write, and the database is a few rows, so
    blocking calls on the event loop are acceptable.
    """

    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS trips (chat_id INTEGER PRIMARY KEY, trip TEXT NOT NULL)"
            )

    async def get(self, chat_id: int) -> Trip | None:
        row = self.db.execute("SELECT trip FROM trips WHERE chat_id = ?", (chat_id,)).fetchone()
        return Trip(**json.loads(row[0])) if row else None

    async def save(self, trip: Trip) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO trips (chat_id, trip) VALUES (?, ?)"
                " ON CONFLICT (chat_id) DO UPDATE SET trip = excluded.trip",
                (trip.chat_id, json.dumps(trip.to_dict())),
            )

    async def delete(self, chat_id: int) -> None:
        with self.db:
            self.db.execute("DELETE FROM trips WHERE chat_id = ?", (chat_id,))

    async def chat_ids(self) -> list[int]:
        return [row[0] for row in self.db.execute("SELECT chat_id FROM trips")]

    def close(self) -> None:
        self.db.close()
