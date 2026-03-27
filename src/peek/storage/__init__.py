import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, NamedTuple

from peek.models import Target, CheckResult


class CheckHistory(NamedTuple):
    timestamp: datetime
    status: str
    latency_ms: Optional[float]
    error: Optional[str]


class UptimePeriods(NamedTuple):
    uptime_24h: float
    uptime_7d: float
    uptime_30d: float


def get_target_id(target: Target) -> str:
    return target.name.lower().replace(" ", "-")


def get_db_path() -> Path:
    xdg_data = os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")
    db_dir = Path(xdg_data) / "peek"
    db_dir.mkdir(parents=True, exist_ok=True)
    return db_dir / "peek.db"


class Storage:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or get_db_path()
        self._conn: Optional[sqlite3.Connection] = None

    def connect(self) -> None:
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        assert self._conn is not None
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS targets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                host TEXT NOT NULL,
                type TEXT NOT NULL,
                group_id TEXT,
                icon TEXT,
                port INTEGER,
                url TEXT,
                expected_status INTEGER DEFAULT 200,
                resolve TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_id TEXT NOT NULL,
                status TEXT NOT NULL,
                latency_ms REAL,
                error TEXT,
                checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (target_id) REFERENCES targets(id)
            )
        """)
        self._conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_checks_target_time 
            ON checks(target_id, checked_at)
        """)
        self._conn.commit()

    def save_target(self, target: Target) -> None:
        assert self._conn is not None
        target_id = get_target_id(target)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO targets 
            (id, name, host, type, group_id, icon, port, url, expected_status, resolve)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                target_id,
                target.name,
                target.host,
                target.type.value,
                target.group,
                target.icon,
                target.port,
                target.url,
                target.expected_status,
                target.resolve,
            ),
        )
        self._conn.commit()

    def save_check(self, target_id: str, result: CheckResult) -> None:
        assert self._conn is not None
        status = "up" if result.success else "down"
        self._conn.execute(
            """
            INSERT INTO checks (target_id, status, latency_ms, error)
            VALUES (?, ?, ?, ?)
        """,
            (target_id, status, result.latency_ms, result.error),
        )
        self._conn.commit()

    def get_uptime(self, target_id: str, hours: int = 24) -> float:
        assert self._conn is not None
        since = datetime.now() - timedelta(hours=hours)
        row = self._conn.execute(
            """
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'up' THEN 1 ELSE 0 END) as up_count
            FROM checks 
            WHERE target_id = ? AND checked_at > ?
        """,
            (target_id, since.isoformat()),
        ).fetchone()

        if row and row["total"] > 0:
            return (row["up_count"] / row["total"]) * 100
        return 100.0

    def get_uptime_periods(self, target_id: str) -> UptimePeriods:
        uptime_24h = self.get_uptime(target_id, hours=24)
        uptime_7d = self.get_uptime(target_id, hours=24 * 7)
        uptime_30d = self.get_uptime(target_id, hours=24 * 30)
        return UptimePeriods(uptime_24h, uptime_7d, uptime_30d)

    def get_history(self, target_id: str, limit: int = 20) -> list[CheckHistory]:
        assert self._conn is not None
        rows = self._conn.execute(
            """
            SELECT checked_at, status, latency_ms, error
            FROM checks
            WHERE target_id = ?
            ORDER BY checked_at DESC
            LIMIT ?
        """,
            (target_id, limit),
        ).fetchall()
        return [
            CheckHistory(
                timestamp=datetime.fromisoformat(row["checked_at"]),
                status=row["status"],
                latency_ms=row["latency_ms"],
                error=row["error"],
            )
            for row in rows
        ]

    def cleanup_old_checks(self, days: int = 30) -> None:
        assert self._conn is not None
        cutoff = datetime.now() - timedelta(days=days)
        self._conn.execute(
            "DELETE FROM checks WHERE checked_at < ?", (cutoff.isoformat(),)
        )
        self._conn.commit()
