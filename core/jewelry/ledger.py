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
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS jewelry_source_ranges (batch_id TEXT NOT NULL, job_id TEXT NOT NULL, "
                    "source_hash TEXT NOT NULL, path TEXT NOT NULL, source_start_us INTEGER NOT NULL, "
                    "duration_us INTEGER NOT NULL, target_start_us INTEGER NOT NULL, "
                    "PRIMARY KEY(batch_id,job_id,target_start_us))"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS jewelry_source_exclusivity (batch_id TEXT NOT NULL, "
                    "source_hash TEXT NOT NULL, job_id TEXT NOT NULL, PRIMARY KEY(batch_id,source_hash))"
                )
        finally:
            connection.close()

    def reserve(
        self, plan: JewelryPlan, *, replace_job_reservations: bool = False
    ) -> None:
        if plan.product_scope is not None:
            self._reserve_ranges(plan, replace_job_reservations)
            return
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
                    if connection.execute(
                        "SELECT 1 FROM jewelry_source_ranges WHERE batch_id=? AND source_hash=? AND job_id<>?",
                        (plan.batch_id, shot.asset.sha256, plan.job_id),
                    ).fetchone():
                        raise ValueError(
                            "Nguồn đã thuộc tác vụ khác; kế hoạch cũ chưa cho phép dùng lại."
                        )
                    if connection.execute(
                        "SELECT 1 FROM jewelry_source_exclusivity WHERE batch_id=? AND source_hash=? AND job_id<>?",
                        (plan.batch_id, shot.asset.sha256, plan.job_id),
                    ).fetchone():
                        raise ValueError(
                            "Nguồn đang dành riêng cho một bài khác trong lô."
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

    def _reserve_ranges(self, plan, replace: bool):
        from .broll_fill import is_repeated_broll

        def origin(shot):
            if is_repeated_broll(plan, shot):
                repeat = shot.source_evidence["repeat"]
                return (
                    repeat["source_hash"],
                    repeat["source_path"],
                    repeat["start_us"],
                    repeat["duration_us"],
                )
            return (
                shot.asset.sha256,
                shot.asset.path,
                shot.source_start_us,
                shot.duration_us,
            )

        ranges = [(shot, origin(shot)) for shot in plan.shots]
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                for _shot, (source_hash, _path, _start, _duration) in ranges:
                    if (
                        connection.execute(
                            "SELECT 1 FROM jewelry_source_exclusivity WHERE batch_id=? AND source_hash=? AND job_id<>?",
                            (plan.batch_id, source_hash, plan.job_id),
                        ).fetchone()
                        or connection.execute(
                            "SELECT 1 FROM jewelry_sources WHERE batch_id=? AND source_hash=? AND job_id<>?",
                            (plan.batch_id, source_hash, plan.job_id),
                        ).fetchone()
                    ):
                        raise ValueError(
                            "Nguồn đang dành riêng cho bài khác; giữ chính sách không dùng lại của bài đó."
                        )
                    if not plan.product_scope.get("reuse_sources", True) and (
                        connection.execute(
                            "SELECT 1 FROM jewelry_sources WHERE batch_id=? AND source_hash=? AND job_id<>?",
                            (plan.batch_id, source_hash, plan.job_id),
                        ).fetchone()
                        or connection.execute(
                            "SELECT 1 FROM jewelry_source_ranges WHERE batch_id=? AND source_hash=? AND job_id<>?",
                            (plan.batch_id, source_hash, plan.job_id),
                        ).fetchone()
                    ):
                        raise ValueError(
                            "Giỏ bài đã chọn không dùng lại nguồn giữa các bài; cần phân bổ nguồn khác."
                        )
                if replace:
                    connection.execute(
                        "DELETE FROM jewelry_source_exclusivity WHERE batch_id=? AND job_id=?",
                        (plan.batch_id, plan.job_id),
                    )
                    connection.execute(
                        "DELETE FROM jewelry_source_ranges WHERE batch_id=? AND job_id=?",
                        (plan.batch_id, plan.job_id),
                    )
                    connection.execute(
                        "DELETE FROM jewelry_sources WHERE batch_id=? AND job_id=?",
                        (plan.batch_id, plan.job_id),
                    )
                connection.executemany(
                    "INSERT OR REPLACE INTO jewelry_source_ranges VALUES (?,?,?,?,?,?,?)",
                    [
                        (
                            plan.batch_id,
                            plan.job_id,
                            *origin_fields,
                            s.target_start_us,
                        )
                        for s, origin_fields in ranges
                    ],
                )
                if not plan.product_scope.get("reuse_sources", True):
                    connection.executemany(
                        "INSERT OR IGNORE INTO jewelry_source_exclusivity VALUES (?,?,?)",
                        [
                            (plan.batch_id, origin_fields[0], plan.job_id)
                            for _shot, origin_fields in ranges
                        ],
                    )
        finally:
            connection.close()

    def exclusive_sources(self, batch_id: str, job_id: str) -> set[str]:
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            return {
                r[0]
                for r in connection.execute(
                    "SELECT source_hash FROM jewelry_source_exclusivity WHERE batch_id=? AND job_id<>? "
                    "UNION SELECT source_hash FROM jewelry_sources WHERE batch_id=? AND job_id<>?",
                    (batch_id, job_id, batch_id, job_id),
                )
            }
        finally:
            connection.close()

    def list(self, batch_id: str) -> list[dict]:
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            legacy = [
                {"sha256": h, "job_id": job, "path": path}
                for h, job, path in connection.execute(
                    "SELECT source_hash,job_id,path FROM jewelry_sources WHERE batch_id=? ORDER BY job_id,source_hash",
                    (batch_id,),
                )
            ]
            ranged = [
                {
                    "sha256": h,
                    "job_id": job,
                    "path": path,
                    "source_start_us": start,
                    "duration_us": duration,
                    "target_start_us": target,
                }
                for h, job, path, start, duration, target in connection.execute(
                    "SELECT source_hash,job_id,path,source_start_us,duration_us,target_start_us "
                    "FROM jewelry_source_ranges WHERE batch_id=? ORDER BY job_id,target_start_us",
                    (batch_id,),
                )
            ]
            return legacy + ranged
        finally:
            connection.close()
