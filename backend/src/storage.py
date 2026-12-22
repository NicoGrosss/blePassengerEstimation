import json
import sqlite3
from contextlib import closing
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


def _snapshot(row: sqlite3.Row) -> dict[str, str | int]:
    result = dict(row)
    estimate = result.pop("estimate_json")
    if estimate:
        result.update(json.loads(estimate))
    return result


class SQLiteStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection, connection:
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
            columns = connection.execute("PRAGMA table_info(occupancy_snapshots)")
            if "estimate_json" not in {column[1] for column in columns}:
                connection.execute("ALTER TABLE occupancy_snapshots ADD COLUMN estimate_json TEXT")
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
        *,
        estimate: dict[str, int] | None = None,
    ) -> dict[str, str | int]:
        timestamp = _utc_timestamp(received_at)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                INSERT INTO occupancy_snapshots (carriage_id, device_count, received_at, estimate_json)
                VALUES (?, ?, ?, ?)
                """,
                (carriage_id, device_count, timestamp, json.dumps(estimate) if estimate else None),
            )
            snapshot_id = cursor.lastrowid
            if snapshot_id is None:
                raise RuntimeError("SQLite did not return the inserted snapshot ID")
        return {
            "id": snapshot_id,
            "carriage_id": carriage_id,
            "device_count": device_count,
            "received_at": timestamp,
            **(estimate or {}),
        }

    def list_carriages(self) -> list[dict[str, str | int]]:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT snapshot.carriage_id, snapshot.device_count, snapshot.received_at,
                       snapshot.estimate_json
                FROM occupancy_snapshots AS snapshot
                JOIN (
                    SELECT carriage_id, MAX(id) AS latest_id
                    FROM occupancy_snapshots
                    GROUP BY carriage_id
                ) AS latest ON latest.latest_id = snapshot.id
                ORDER BY snapshot.carriage_id
                """
            ).fetchall()
        return [_snapshot(row) for row in rows]

    def get_current(self, carriage_id: str) -> dict[str, str | int] | None:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                """
                SELECT id, carriage_id, device_count, received_at, estimate_json
                FROM occupancy_snapshots
                WHERE carriage_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (carriage_id,),
            ).fetchone()
        return _snapshot(row) if row is not None else None

    def get_history(
        self,
        carriage_id: str,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, str | int]]:
        query = """
            SELECT id, carriage_id, device_count, received_at, estimate_json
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

        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(query, parameters).fetchall()
        return [_snapshot(row) for row in reversed(rows)]
