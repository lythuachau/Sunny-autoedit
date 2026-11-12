from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import JewelryPlan


class SourceLedger:
    def __init__(self, database: Path):
        self.path = database
        database.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(database, timeout=15)
        try:
            with connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS jewelry_sources (batch_id TEXT NOT NULL, source_hash TEXT NOT NULL, "
                    "job_id TEXT NOT NULL, path TEXT NOT NULL, PRIMARY KEY(batch_id,source_hash))"
                )
        finally:
            connection.close()

    def reserve(
        self, plan: JewelryPlan, *, replace_job_reservations: bool = False
    ) -> None:
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                for shot in plan.shots:
                    row = connection.execute(
                        "SELECT job_id,path FROM jewelry_sources WHERE batch_id=? AND source_hash=?",
                        (plan.batch_id, shot.asset.sha256),
                    ).fetchone()
                    if row and row[0] != plan.job_id:
                        raise ValueError(
                            f"Source đã được phân cho video khác trong lô: {Path(row[1]).name}; cần hỏi người dùng"
                        )
                if replace_job_reservations:
                    connection.execute(
                        "DELETE FROM jewelry_sources WHERE batch_id=? AND job_id=?",
                        (plan.batch_id, plan.job_id),
                    )
                for shot in plan.shots:
                    connection.execute(
                        "INSERT OR IGNORE INTO jewelry_sources VALUES (?, ?, ?, ?)",
                        (
                            plan.batch_id,
                            shot.asset.sha256,
                            plan.job_id,
                            shot.asset.path,
                        ),
                    )
        finally:
            connection.close()

    def list(self, batch_id: str) -> list[dict]:
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            return [
                {"sha256": h, "job_id": job, "path": path}
                for h, job, path in connection.execute(
                    "SELECT source_hash,job_id,path FROM jewelry_sources WHERE batch_id=? ORDER BY job_id,source_hash",
                    (batch_id,),
                )
            ]
        finally:
            connection.close()
