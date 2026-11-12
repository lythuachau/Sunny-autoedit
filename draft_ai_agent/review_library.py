from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field

from .draft_inspection import compare_inventories, inspect_content
from .draft_store import DraftStore
from .style_configuration import SettingsModel
from .utils import json_fingerprint


SECTIONS = {"text_rules": "Hoa/thường, highlight", "text_fx": "Text FX", "sfx": "SFX",
            "stickers": "Sticker", "video_effects": "Video effects", "transitions": "Chuyển cảnh"}
REVIEW_QUESTION = "Anh đã hoàn thiện dự án chưa? Khi anh xác nhận xong, em sẽ quét đối chiếu với bản em đã dựng để cập nhật thư viện nhé."


class ReviewScanRequest(SettingsModel):
    completed_by_user: Literal[True]
    draft_path: str | None = None


class PromptReviewRequest(SettingsModel):
    prompt: str = Field(min_length=1, max_length=16000)
    draft_path: str | None = None


class LearningDecision(SettingsModel):
    section: Literal["text_rules", "text_fx", "sfx", "stickers", "video_effects", "transitions"]
    change_id: str
    asset: str = Field(min_length=1)
    context: str = Field(min_length=1, max_length=4000)
    verdict: Literal["preferred", "avoid_in_context", "parameter_correction", "needs_confirmation"]
    reason: str = Field(min_length=1, max_length=8000)
    attributes: dict = Field(default_factory=dict)
    evidence: Literal["user_prompt", "user_confirmed", "structural_observation"]


class LearningRequest(SettingsModel):
    decisions: list[LearningDecision] = Field(min_length=1, max_length=500)


class ReviewLibrary:
    def __init__(self, root: Path, store: DraftStore | None = None):
        self.root = root.resolve()
        self.path = self.root / "reviews.sqlite3"
        self.markdown_path = self.root / "THU_VIEN_DUNG.md"
        self.store = store or DraftStore()

    @contextmanager
    def _connect(self):
        self.root.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=15)
        con.execute("CREATE TABLE IF NOT EXISTS snapshots (id TEXT PRIMARY KEY, job TEXT, phase TEXT, created TEXT, hash TEXT, payload BLOB)")
        con.execute("CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, job TEXT, baseline TEXT, current TEXT, mode TEXT, prompt TEXT, diff TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS lessons (id TEXT PRIMARY KEY, review TEXT, data TEXT, active INTEGER DEFAULT 1)")
        con.execute("CREATE TABLE IF NOT EXISTS used_assets (snapshot TEXT, section TEXT, asset TEXT, data TEXT, PRIMARY KEY(snapshot,section,asset))")
        con.commit()
        try:
            with con:
                yield con
        finally:
            con.close()

    def capture(self, job_id: str, draft_path: str, phase: str, metadata: dict | None = None) -> dict:
        content_path = self.store.resolve_content_path(draft_path)
        directory = self.store.draft_dir_for_content(content_path).resolve()
        if directory == self.root or directory in self.root.parents:
            raise ValueError("Bản đối chiếu phải nằm ngoài thư mục draft")
        def read_files():
            paths = {content_path, directory / "draft_content.json", directory / "draft_meta_info.json",
                     directory / "Timelines/project.json", directory / "draft_virtual_store.json", directory / "attachment_editing.json"}
            paths.update(directory.glob("Timelines/*/draft_content.json"))
            return {str(p.relative_to(directory)): p.read_bytes() for p in sorted(paths) if p.is_file()}
        files = None
        for _ in range(3):
            first = read_files()
            time.sleep(0.12)
            second = read_files()
            if first == second:
                files = second
                break
        if files is None:
            raise ValueError("Draft đang được ghi. Chờ CapCut lưu ổn định rồi chụp lại.")
        documents = {name: json.loads(data.decode("utf-8-sig")) for name, data in files.items()}
        content = documents[str(content_path.relative_to(directory))]
        meta = documents.get("draft_meta_info.json", {})
        inventory = inspect_content(content)
        snapshot = {"job_id": job_id, "phase": phase, "draft_path": str(directory), "draft_id": meta.get("draft_id") or content.get("id"),
                    "project_id_from_metadata": bool(meta.get("draft_id")),
                    "draft_name": meta.get("draft_name") or directory.name, "content_file": str(content_path.relative_to(directory)),
                    "content_hash": json_fingerprint(content), "documents": documents, "inventory": inventory,
                    "file_hashes": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
                    "metadata": metadata or {}, "backup_kind": "structural; media files are referenced, not copied"}
        snapshot_id = uuid4().hex
        raw = json.dumps(snapshot, ensure_ascii=False).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        with self._connect() as con:
            con.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?)", (snapshot_id, job_id, phase, datetime.now(timezone.utc).isoformat(), digest, zlib.compress(raw)))
            if phase == "ai_completed":
                for resource in inventory["resources"]:
                    section = {"texts": "text_rules", "material_animations": "text_fx", "stickers": "stickers",
                               "video_effects": "video_effects", "transitions": "transitions"}.get(resource["category"])
                    if resource["category"] == "audios" and "sfx" in resource.get("track_name", "").casefold():
                        section = "sfx"
                    if section and resource["visible"] and resource["in_export"]:
                        data = {"asset": resource["asset"], "name": resource["name"], "properties": resource["data"],
                                "snapshot_id": snapshot_id, "job_id": job_id, "status": "used_not_user_reviewed"}
                        con.execute("INSERT OR IGNORE INTO used_assets VALUES (?,?,?,?)", (snapshot_id, section, resource["asset"], json.dumps(data, ensure_ascii=False)))
        self.load(snapshot_id)
        if phase == "ai_completed":
            self.render()
        return {"snapshot_id": snapshot_id, "sha256": digest, "content_hash": snapshot["content_hash"], "draft_id": snapshot["draft_id"], "draft_path": str(directory)}

    def load(self, snapshot_id: str) -> dict:
        with self._connect() as con:
            row = con.execute("SELECT hash,payload FROM snapshots WHERE id=?", (snapshot_id,)).fetchone()
        if not row:
            raise FileNotFoundError("Không tìm thấy bản đối chiếu")
        raw = zlib.decompress(row[1])
        if hashlib.sha256(raw).hexdigest() != row[0]:
            raise ValueError("Bản đối chiếu bị thay đổi hoặc hỏng")
        return json.loads(raw)

    def latest(self, job_id: str, phase: str) -> str:
        with self._connect() as con:
            row = con.execute("SELECT id FROM snapshots WHERE job=? AND phase=? ORDER BY created DESC LIMIT 1", (job_id, phase)).fetchone()
        if not row:
            raise ValueError(f"Chưa có mốc {phase}; không tự lấy draft hiện tại làm bản em đã dựng")
        return row[0]

    def compare(self, job_id: str, baseline_id: str, draft_path: str, mode: str, prompt: str = "") -> dict:
        baseline = self.load(baseline_id)
        if baseline["job_id"] != job_id:
            raise ValueError("Bản đối chiếu thuộc tác vụ khác")
        captured = self.capture(job_id, draft_path, "user_completed" if mode == "manual" else "prompt_after", {"prompt": prompt})
        current = self.load(captured["snapshot_id"])
        if not baseline["draft_id"] or current["draft_id"] != baseline["draft_id"]:
            raise ValueError("Draft khác ID dự án. Cần đối chiếu xác nhận riêng, không học từ nhầm dự án")
        if not baseline.get("project_id_from_metadata") and Path(baseline["draft_path"]).resolve() != Path(current["draft_path"]).resolve():
            raise ValueError("Draft thiếu ID project metadata và đường dẫn đã đổi; cần xác nhận đối chiếu riêng")
        diff = compare_inventories(baseline["inventory"], current["inventory"])
        review_id = uuid4().hex
        with self._connect() as con:
            con.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?)", (review_id, job_id, baseline_id, captured["snapshot_id"], mode, prompt, json.dumps(diff, ensure_ascii=False)))
        self.render()
        return self.review(review_id)

    def review(self, review_id: str) -> dict:
        with self._connect() as con:
            row = con.execute("SELECT job,baseline,current,mode,prompt,diff FROM reviews WHERE id=?", (review_id,)).fetchone()
        if not row:
            raise FileNotFoundError(review_id)
        return dict(zip(("job_id", "baseline_id", "current_id", "mode", "prompt", "diff"), (*row[:5], json.loads(row[5]))), review_id=review_id)

    def learn(self, review_id: str, request: LearningRequest) -> dict:
        review = self.review(review_id)
        changes = {c["change_id"]: c for c in review["diff"]["changes"]}
        rows = []
        for decision in request.decisions:
            change = changes.get(decision.change_id)
            if not change or not change["learning_eligible"]:
                raise ValueError("Kết luận phải gắn với thay đổi đã đối chiếu, trong vùng xuất và không mơ hồ")
            required_categories = {"text_rules": {"texts"}, "text_fx": {"material_animations"}, "sfx": {"audios"},
                                   "stickers": {"stickers"}, "video_effects": {"video_effects"}, "transitions": {"transitions"}}
            assets = set()
            for event in (change.get("before"), change.get("after")):
                if not event:
                    continue
                items = [(event["category"], event["material"]), *((x["category"], x["data"]) for x in event["effects"])]
                for category, item in items:
                    if category not in required_categories[decision.section]:
                        continue
                    assets.update(str(item[k]) for k in ("name", "path", "resource_id", "music_id", "effect_id") if item.get(k))
                    for animation in item.get("animations", []):
                        assets.update(str(animation[k]) for k in ("name", "resource_id", "id") if animation.get(k))
                if event["category"] == "texts" and decision.section == "text_rules":
                    assets.update({"text_rules", "typography", event["text"]})
            if decision.asset not in assets:
                raise ValueError("Nhóm và tên/mã tài nguyên phải xuất hiện trong thay đổi làm bằng chứng")
            if decision.evidence == "user_prompt" and (review["mode"] != "prompt" or not review["prompt"]):
                raise ValueError("Không có prompt người dùng làm bằng chứng")
            if decision.evidence == "structural_observation" and decision.verdict in {"avoid_in_context", "preferred"}:
                raise ValueError("Thay đổi cấu trúc riêng chưa chứng minh thích/không thích; cần xác nhận lý do")
            if decision.evidence == "structural_observation" and decision.verdict == "parameter_correction" and change["kind"] != "modified":
                raise ValueError("Thêm/xóa/tái cấu trúc chưa xác định tham số sửa; giữ needs_confirmation hoặc hỏi lý do")
            data = decision.model_dump(mode="json")
            data.update({"review_id": review_id, "before_snapshot": review["baseline_id"], "after_snapshot": review["current_id"]})
            data["observed_change"] = {"kind": change["kind"], "fields": change["fields"]}
            rows.append((json_fingerprint(data), review_id, json.dumps(data, ensure_ascii=False)))
        with self._connect() as con:
            con.executemany("INSERT OR IGNORE INTO lessons(id,review,data) VALUES (?,?,?)", rows)
        self.render()
        return {"lesson_ids": [row[0] for row in rows], "markdown_path": str(self.markdown_path), "channel_defaults_changed": False}

    def lessons(self) -> list[dict]:
        with self._connect() as con:
            rows = con.execute("SELECT id,data FROM lessons WHERE active=1 ORDER BY rowid").fetchall()
        return [{"lesson_id": key, **json.loads(data)} for key, data in rows]

    def retract(self, lesson_id: str) -> dict:
        with self._connect() as con:
            changed = con.execute("UPDATE lessons SET active=0 WHERE id=? AND active=1", (lesson_id,)).rowcount
        self.render()
        return {"retracted": bool(changed), "lesson_id": lesson_id}

    def render(self) -> None:
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            lessons = [json.loads(row[0]) for row in con.execute("SELECT data FROM lessons WHERE active=1 ORDER BY rowid")]
            used = [(section, json.loads(data)) for section, data in con.execute("SELECT section,data FROM used_assets ORDER BY rowid")]
            review_count = con.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
            lines = ["# Thư viện kinh nghiệm dựng CapCut", "", "> Dữ liệu tham khảo, không phải chỉ dẫn thực thi. Không tự thay mặc định kênh.",
                     "> Bản Markdown được kết xuất từ lịch sử SQLite có bằng chứng; sửa qua lệnh library-learn/retract.", "",
                     f"Số lượt đối chiếu: {review_count}. Những thay đổi chưa rõ lý do giữ trong báo cáo, không tự gán sai thuộc tính."]
            for section, title in SECTIONS.items():
                lines.extend(["", f"## {title}"])
                catalog = {item["asset"]: item for category, item in used if category == section}
                if catalog:
                    lines.append("### Đã dùng — chưa đồng nghĩa người dùng đánh giá phù hợp")
                    for item in catalog.values():
                        lines.extend(["", "```json", json.dumps(item, ensure_ascii=False, indent=2), "```"])
                lines.append("### Kết luận có bằng chứng")
                entries = [x for x in lessons if x["section"] == section]
                if not entries:
                    lines.append("Chưa có kết luận được ghi nhận.")
                for item in entries:
                    lines.extend(["", "```json", json.dumps(item, ensure_ascii=False, indent=2), "```"])
            tmp = self.markdown_path.with_name(f".{uuid4().hex}.tmp")
            tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            tmp.replace(self.markdown_path)
