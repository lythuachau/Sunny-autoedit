"""CapCut International (app_id=359289) Effect, Animation, Mask & Transition Metadata Base Types."""

from enum import Enum
import re
import unicodedata
from typing import List, Dict, Any, TypeVar, Optional


def _normalize_lookup_key(text: str) -> str:
    """Normalize display title / identifier for case- and separator-insensitive O(1) lookup."""
    s = unicodedata.normalize("NFC", str(text).strip()).casefold()
    return re.sub(r"[\s_\-]+", "", s)


class EffectParam:
    """Effect parameter specification (normalized 0.0~1.0 range in draft JSON)."""

    name: str
    default_value: float
    min_value: float
    max_value: float

    def __init__(self, name: str, default_value: float, min_value: float, max_value: float):
        self.name = name
        self.default_value = default_value
        self.min_value = min_value
        self.max_value = max_value


class EffectParamInstance(EffectParam):
    """Instantiated effect parameter bound to a segment effect."""

    index: int
    value: float

    def __init__(self, meta: EffectParam, index: int, value: float):
        super().__init__(meta.name, meta.default_value, meta.min_value, meta.max_value)
        self.index = index
        self.value = value

    def export_json(self) -> Dict[str, Any]:
        return {
            "default_value": self.default_value,
            "max_value": self.max_value,
            "min_value": self.min_value,
            "name": self.name,
            "parameterIndex": self.index,
            "portIndex": 0,
            "value": self.value,
        }


class EffectMeta:
    """Metadata for CapCut International video effects, character effects, filters, fonts, and voice filters."""

    name: str
    is_vip: bool
    resource_id: str
    effect_id: str
    md5: str
    params: List[EffectParam]

    def __init__(
        self,
        name: str,
        is_vip: bool,
        resource_id: str,
        effect_id: str,
        md5: str,
        params: List[EffectParam] = [],
    ):
        self.name = name
        self.is_vip = is_vip
        self.resource_id = resource_id
        self.effect_id = effect_id
        self.md5 = md5
        self.params = list(params) if params else []

    def parse_params(self, params: Optional[List[Optional[float]]]) -> List[EffectParamInstance]:
        """Parse 0~100 user parameter values into native [min_value, max_value] instances."""
        ret: List[EffectParamInstance] = []
        if params is None:
            params = []
        for i, param in enumerate(self.params):
            val = param.default_value
            if i < len(params):
                input_v = params[i]
                if input_v is not None:
                    if input_v < 0 or input_v > 100:
                        raise ValueError("Invalid parameter value %f within %s" % (input_v, str(param)))
                    val = param.min_value + (param.max_value - param.min_value) * input_v / 100.0
            ret.append(EffectParamInstance(param, i, val))
        return ret


EffectEnumSubclass = TypeVar("EffectEnumSubclass", bound="EffectEnum")
_ENUM_LOOKUP_CACHE: Dict[type, Dict[str, Any]] = {}


class EffectEnum(Enum):
    """Base enum class providing O(1) resolution by enum key, CapCut title, alias, or resource_id/effect_id."""

    @classmethod
    def _build_lookup_index(cls) -> Dict[str, Any]:
        index: Dict[str, Any] = {}
        for effect in cls:
            val = effect.value
            res_id = str(getattr(val, "resource_id", "") or "")
            eff_id = str(getattr(val, "effect_id", "") or "")
            if res_id:
                index.setdefault(res_id, effect)
            if eff_id:
                index.setdefault(eff_id, effect)
            norm_key = _normalize_lookup_key(effect.name)
            if norm_key:
                index.setdefault(norm_key, effect)
                if not norm_key.startswith("cc"):
                    index.setdefault("cc" + norm_key, effect)
            val_name = getattr(val, "name", None) or getattr(val, "title", None)
            if val_name:
                norm_title = _normalize_lookup_key(val_name)
                if norm_title:
                    index.setdefault(norm_title, effect)
                    if not norm_title.startswith("cc"):
                        index.setdefault("cc" + norm_title, effect)
        aliases = getattr(cls, "__aliases__", None)
        if isinstance(aliases, dict):
            for alias_key, target_id_or_name in aliases.items():
                target = index.get(str(target_id_or_name)) or index.get(_normalize_lookup_key(target_id_or_name))
                if target is not None:
                    index.setdefault(_normalize_lookup_key(alias_key), target)
                    index.setdefault(str(alias_key).strip(), target)
        _ENUM_LOOKUP_CACHE[cls] = index
        return index

    @classmethod
    def from_name(cls: "type[EffectEnumSubclass]", name: str) -> EffectEnumSubclass:
        """Resolve a CapCut effect/transition/animation/font/mask by name, title, or resource_id."""
        raw_query = str(name).strip()
        if not raw_query:
            raise ValueError(f"Effect named '{name}' not found")
        index = _ENUM_LOOKUP_CACHE.get(cls)
        if index is None:
            index = cls._build_lookup_index()
        hit = index.get(raw_query) or index.get(_normalize_lookup_key(raw_query))
        if hit is not None:
            return hit
        raise ValueError(f"Effect named '{name}' not found")


class AnimationMeta:
    """CapCut International video/text intro, outro, group, and loop animation metadata."""

    title: str
    is_vip: bool
    duration: int
    resource_id: str
    effect_id: str
    md5: str

    def __init__(self, title: str, is_vip: bool, duration: float, resource_id: str, effect_id: str, md5: str):
        self.title = title
        self.is_vip = is_vip
        self.duration = int(round(duration * 1e6))
        self.resource_id = resource_id
        self.effect_id = effect_id
        self.md5 = md5


class MaskMeta:
    """CapCut International video mask metadata."""

    name: str
    resource_type: str
    resource_id: str
    effect_id: str
    md5: str
    default_aspect_ratio: float

    def __init__(
        self,
        name: str,
        resource_type: str,
        resource_id: str,
        effect_id: str,
        md5: str,
        default_aspect_ratio: float,
    ):
        self.name = name
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.effect_id = effect_id
        self.md5 = md5
        self.default_aspect_ratio = default_aspect_ratio


class TransitionMeta:
    """CapCut International transition metadata."""

    name: str
    is_vip: bool
    resource_id: str
    effect_id: str
    md5: str
    default_duration: int
    is_overlap: bool

    def __init__(
        self,
        name: str,
        is_vip: bool,
        resource_id: str,
        effect_id: str,
        md5: str,
        default_duration: float,
        is_overlap: bool,
    ):
        self.name = name
        self.is_vip = is_vip
        self.resource_id = resource_id
        self.effect_id = effect_id
        self.md5 = md5
        self.default_duration = int(round(default_duration * 1e6))
        self.is_overlap = is_overlap
