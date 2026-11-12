import os
from collections import OrderedDict
from typing import Dict, Optional
import config
import src.pyJianYingDraft as draft


class DiskBackedDraftCache(OrderedDict):
    """
    LRU Draft Cache with automatic disk reload when a draft exists in `config.DRAFT_DIR/<draft_id>`
    after a process restart or cache eviction, plus revision tracking.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.revisions: Dict[str, int] = {}

    def _try_load_from_disk(self, key: str) -> Optional["draft.ScriptFile"]:
        if not key or not isinstance(key, str):
            return None
        draft_dir = os.path.join(config.DRAFT_DIR, key)
        if not os.path.isdir(draft_dir):
            return None
        content_path = os.path.join(draft_dir, "draft_content.json")
        info_path = os.path.join(draft_dir, "draft_info.json")
        target_json = content_path if os.path.isfile(content_path) else (info_path if os.path.isfile(info_path) else "")
        if not target_json:
            return None
        try:
            script = draft.ScriptFile.load_template(target_json)
            script.dual_file_compatibility = True
            script.save_path = content_path
            super().__setitem__(key, script)
            self.revisions.setdefault(key, 1)
            return script
        except Exception:
            return None

    def __contains__(self, key: object) -> bool:
        if super().__contains__(key):
            return True
        if isinstance(key, str) and self._try_load_from_disk(key) is not None:
            return True
        return False

    def __getitem__(self, key: str) -> "draft.ScriptFile":
        if not super().__contains__(key):
            loaded = self._try_load_from_disk(key)
            if loaded is not None:
                return loaded
        return super().__getitem__(key)

    def get(self, key: str, default=None):
        if key in self:
            return self[key]
        return default

    def bump_revision(self, key: str) -> int:
        rev = self.revisions.get(key, 0) + 1
        self.revisions[key] = rev
        return rev

    def get_revision(self, key: str) -> int:
        return self.revisions.get(key, 1)

    def clear_memory_only(self) -> None:
        """Evict in-memory ScriptFile instances while keeping disk drafts intact."""
        super().clear()


DRAFT_CACHE: Dict[str, "draft.ScriptFile"] = DiskBackedDraftCache()
MAX_CACHE_SIZE = 100


def update_cache(key: str, value: "draft.ScriptFile") -> None:
    """Update LRU cache and increment draft revision."""
    if OrderedDict.__contains__(DRAFT_CACHE, key):
        DRAFT_CACHE.pop(key)
    elif len(DRAFT_CACHE) >= MAX_CACHE_SIZE:
        print(f"{key}, Cache is full, deleting the least recently used item")
        DRAFT_CACHE.popitem(last=False)
    DRAFT_CACHE[key] = value
    if isinstance(DRAFT_CACHE, DiskBackedDraftCache):
        DRAFT_CACHE.bump_revision(key)
