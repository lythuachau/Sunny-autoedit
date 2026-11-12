from __future__ import annotations

import json
from collections import Counter
from copy import deepcopy

from .utils import json_fingerprint


def text_payload(material: dict) -> dict:
    try:
        value = json.loads(material.get("content") or "{}")
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def active_content(content: dict) -> dict:
    result = deepcopy(content)
    export = content.get("config", {}).get("export_range") or {"start": 0, "duration": content.get("duration", 0)}
    lo, hi = export.get("start", 0), export.get("start", 0) + export.get("duration", 0)
    for track in result.get("tracks", []):
        track["segments"] = [s for s in track.get("segments", []) if track.get("visible", True) and s.get("visible", True)
                             and s.get("target_timerange", {}).get("start", 0) < hi
                             and sum(s.get("target_timerange", {}).get(k, 0) for k in ("start", "duration")) > lo]
    return result


def semantic_material(material: dict) -> dict:
    ignored = {"id", "unique_id", "constant_material_id", "request_id", "icon_url", "preview_cover_url", "algorithm_artifact_path"}
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in ignored and k != "draft"}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    result = clean(material)
    if "content" in material:
        result["content"] = text_payload(material)
    return result


def inspect_content(content: dict) -> dict:
    events, resources = [], []
    export = content.get("config", {}).get("export_range") or {"start": 0, "duration": content.get("duration", 0)}
    export_lo, export_hi = export["start"], export["start"] + export["duration"]

    def walk(draft, scope, offset=0.0, rate=1.0, window=None, enabled=True, ancestors=()):
        if draft.get("id") and draft["id"] in ancestors:
            raise ValueError("Clip ghép tham chiếu vòng lặp")
        index = {str(x["id"]): (cat, x) for cat, rows in draft.get("materials", {}).items() if isinstance(rows, list)
                 for x in rows if isinstance(x, dict) and x.get("id")}
        for track in draft.get("tracks", []):
            for segment in track.get("segments", []):
                timing = segment.get("target_timerange") or {"start": 0, "duration": 0}
                start = offset + timing["start"] / rate
                end = start + timing["duration"] / rate
                if window:
                    start, end = max(start, window[0]), min(end, window[1])
                visible = enabled and track.get("visible", True) and segment.get("visible", True)
                in_export = end > max(start, export_lo) and start < export_hi
                category, material = index.get(str(segment.get("material_id")), ("unknown", {}))
                extras = [(cat, item) for ref in segment.get("extra_material_refs", []) if (entry := index.get(str(ref))) for cat, item in [entry]]
                payload = text_payload(material)
                event_key = scope + "/" + str(segment.get("id", ""))
                refs = []
                for cat, item in [(category, material), *extras]:
                    if not item:
                        continue
                    asset = str(item.get("resource_id") or item.get("music_id") or item.get("effect_id") or item.get("path") or item.get("name") or item.get("id"))
                    resource = {"category": cat, "asset": asset, "name": item.get("name", ""), "material_id": item.get("id"),
                                "event_key": event_key, "track_name": track.get("name", ""), "visible": visible, "in_export": in_export,
                                "start_us": round(start), "end_us": round(end), "data": semantic_material(item)}
                    resources.append(resource)
                    if cat not in {"drafts", category} or item is not material:
                        refs.append({"category": cat, "data": semantic_material(item)})
                events.append({"key": event_key, "scope": scope, "segment_id": segment.get("id"), "track_type": track.get("type"),
                               "category": category, "name": material.get("name", ""), "text": payload.get("text", ""),
                               "media": material.get("path", ""), "source": segment.get("source_timerange"),
                               "start_us": round(start), "end_us": round(end), "visible": visible, "in_export": in_export,
                               "volume": segment.get("volume"), "speed": segment.get("speed"), "clip": segment.get("clip"),
                               "keyframes": segment.get("common_keyframes", []), "material": semantic_material(material), "effects": refs})
                for cat, item in [(category, material), *extras]:
                    if cat == "drafts" and item.get("draft"):
                        source = segment.get("source_timerange") or {"start": 0, "duration": timing["duration"]}
                        if source.get("duration", timing["duration"]) <= 0 or timing["duration"] <= 0:
                            continue
                        child_rate = rate * (source.get("duration", timing["duration"]) / timing["duration"])
                        walk(item["draft"], scope + "/" + str(item["id"]), offset + timing["start"] / rate - source["start"] / child_rate,
                             child_rate, (start, end), visible, (*ancestors, draft.get("id")))

    walk(content, "main")
    active = [x for x in resources if x["visible"] and x["in_export"]]
    return {"schema_version": 1, "draft_id": content.get("id"), "duration_us": content.get("duration"), "export_range": export,
            "events": events, "resources": resources, "active_resource_counts": dict(Counter(x["category"] for x in active)),
            "fingerprint": json_fingerprint(content), "perception": {"audio_listened": False, "video_previewed": False}}


def compare_inventories(before: dict, after: dict) -> dict:
    old = {x["key"]: x for x in before["events"]}
    new = {x["key"]: x for x in after["events"]}
    matches = {key: key for key in old.keys() & new.keys()}
    remaining_old, remaining_new = set(old) - matches.keys(), set(new) - set(matches.values())
    def identity(event):
        return (event["track_type"], event["text"].casefold(), event["media"].replace("\\", "/").casefold(),
                json.dumps(event["source"], sort_keys=True), event["name"] if not event["text"] and not event["media"] else "")
    ambiguous = []
    for key in sorted(remaining_old):
        candidates = [other for other in remaining_new if identity(old[key]) == identity(new[other])]
        same_old = [other for other in remaining_old if identity(old[key]) == identity(old[other])]
        if len(candidates) == len(same_old) == 1:
            matches[key] = candidates[0]
            remaining_new.remove(candidates[0])
        elif candidates:
            ambiguous.append(key)
            ambiguous.extend(candidates)
    remaining_old -= matches.keys()
    changes = []
    fields = ("text", "source", "start_us", "end_us", "visible", "in_export", "volume", "speed", "clip", "keyframes", "material", "effects")
    for key, other in matches.items():
        changed = [field for field in fields if old[key].get(field) != new[other].get(field)]
        if changed:
            changes.append({"kind": "modified", "before": old[key], "after": new[other], "fields": changed, "reason_status": "needs_context"})
    for key in sorted(remaining_old):
        changes.append({"kind": "removed_or_restructured", "before": old[key], "after": None, "fields": [], "reason_status": "unknown"})
    for key in sorted(remaining_new):
        changes.append({"kind": "added_or_restructured", "before": None, "after": new[key], "fields": [], "reason_status": "unknown"})
    for change in changes:
        change["change_id"] = json_fingerprint(change)[:24]
        event = change.get("before") or change["after"]
        change["learning_eligible"] = bool(event["visible"] and event["in_export"] and event["key"] not in ambiguous)
    return {"changes": changes, "ambiguous_matches": ambiguous, "unchanged": len(matches) - sum(x["kind"] == "modified" for x in changes),
            "note": "Xóa/cắt không tự chứng minh tài nguyên sai. Cần lý do hoặc đánh giá ngữ cảnh trước khi đổi thuộc tính."}
