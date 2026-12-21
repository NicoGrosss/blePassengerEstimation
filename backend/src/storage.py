import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _utc_timestamp(value: datetime | None = None) -> str:
    timestamp = value or datetime.now(timezone.utc)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone")
    return (
        timestamp.astimezone(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class SQLiteStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS occupancy_snapshots (
                    id INTEGER PRIMARY KEY,
                    carriage_id TEXT NOT NULL,
                    device_count INTEGER NOT NULL CHECK (device_count >= 0),
                    received_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_occupancy_snapshots_carriage_time
                ON occupancy_snapshots (carriage_id, received_at)
                """
            )

    def add_snapshot(
        self,
        carriage_id: str,
        device_count: int,
        received_at: datetime | None = None,
    ) -> dict[str, str | int]:
        timestamp = _utc_timestamp(received_at)
        with sqlite3.connect(self.path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO occupancy_snapshots (carriage_id, device_count, received_at)
                VALUES (?, ?, ?)
                """,
                (carriage_id, device_count, timestamp),
            )
            snapshot_id = cursor.lastrowid
            if snapshot_id is None:
                raise RuntimeError("SQLite did not return the inserted snapshot ID")
        return {
            "id": snapshot_id,
            "carriage_id": carriage_id,
            "device_count": device_count,
            "received_at": timestamp,
        }

    def list_carriages(self) -> list[dict[str, str | int]]:
        with sqlite3.connect(self.path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT snapshot.carriage_id, snapshot.device_count, snapshot.received_at
                FROM occupancy_snapshots AS snapshot
                JOIN (
                    SELECT carriage_id, MAX(id) AS latest_id
                    FROM occupancy_snapshots
                    GROUP BY carriage_id
                ) AS latest ON latest.latest_id = snapshot.id
                ORDER BY snapshot.carriage_id
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_current(self, carriage_id: str) -> dict[str, str | int] | None:
        with sqlite3.connect(self.path) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                """
                SELECT id, carriage_id, device_count, received_at
                FROM occupancy_snapshots
                WHERE carriage_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (carriage_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_history(
        self,
        carriage_id: str,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, str | int]]:
        query = """
            SELECT id, carriage_id, device_count, received_at
            FROM occupancy_snapshots
            WHERE carriage_id = ?
        """
        parameters: list[str | int] = [carriage_id]
        if from_time is not None:
            query += " AND received_at >= ?"
            parameters.append(_utc_timestamp(from_time))
        if to_time is not None:
            query += " AND received_at <= ?"
            parameters.append(_utc_timestamp(to_time))
        query += " ORDER BY received_at DESC, id DESC LIMIT ?"
        parameters.append(limit)

        with sqlite3.connect(self.path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(query, parameters).fetchall()
        return [dict(row) for row in reversed(rows)]
