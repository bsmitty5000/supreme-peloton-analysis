from enum import Enum
import json
import sqlite3

from peloton.models import PerformanceData
from peloton.utils import RideType, classify_ride, require


class PelotonDB:
    def __init__(self, path: str = "peloton.db"):
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self):
        self._conn.execute(
          """
            CREATE TABLE IF NOT EXISTS workouts (
                id                  TEXT PRIMARY KEY,
                created_at          INTEGER,
                ride_type           INTEGER,    -- RideType enum
                ride_title          TEXT,
                raw                 TEXT
        )
          """)
        self._conn.execute(
          """
            CREATE TABLE IF NOT EXISTS performance (  
                workout_id  TEXT PRIMARY KEY,
                data        TEXT
        )
          """)
        self._conn.commit()

    def has_performance(self, workout_id: str) -> bool:
        ...

    def save_performance(self, workout_id: str, raw_performance: dict):
        self._conn.execute(
            """
            INSERT OR REPLACE INTO performance
                (workout_id, data)
            VALUES (?, ?)
            """,
            (
                workout_id,
                json.dumps(raw_performance),),
        )
        self._conn.commit()

    def get_performance(self, workout_id: str) -> PerformanceData | None:
        row = self._conn.execute(
            "SELECT data FROM performance WHERE workout_id = ? LIMIT 1", (workout_id,)
        ).fetchone()
        if row is None:
            return None
        return PerformanceData.model_validate(json.loads(row["data"]))

    def get_workout_title(self, workout_id: str) -> str:
        row = self._conn.execute(
            "SELECT ride_title FROM workouts WHERE id = ? LIMIT 1", (workout_id,)
        ).fetchone()
        if row is None:
            return ''
        return row["ride_title"]


    def get_workout_ids(self) -> list[str]:
        rows = self._conn.execute("SELECT id FROM workouts").fetchall()
        return [row["id"] for row in rows]

    def workout_count(self) -> int:
      row = self._conn.execute("SELECT COUNT(*) FROM workouts").fetchone()
      return row[0]
    
    def has_workout(self, id: str) -> bool:
        row = self._conn.execute(
          "SELECT 1 FROM workouts WHERE id = ? LIMIT 1", (id,)
        ).fetchone()
        return row is not None

    def latest_workout_time(self) -> int | None:
        row = self._conn.execute(
            "SELECT MAX(created_at) FROM workouts"
        ).fetchone()
        return row[0] if row else None

    def save_workout(self, raw_workout: dict) -> bool:
        
        ride_details = raw_workout.get('ride', {})
        if not ride_details:
            return False

        (ride_title, ride_type) = classify_ride(ride_details)

        if not ride_title or ride_type == RideType.UNKNOWN:
            return False

        try:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO workouts
                    (id, created_at, ride_type, ride_title, raw)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    require(raw_workout, 'id'),
                    require(raw_workout, 'created_at'),
                    ride_type.value,
                    ride_title,
                    json.dumps(raw_workout),),
            )
            self._conn.commit()
        except:
            return False
        return True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self._conn.close()