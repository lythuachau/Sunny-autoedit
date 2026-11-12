"""CapCut International (app_id=359289, v9.7.1.4203) Speech-to-Song Metadata."""

from .effect_meta import EffectEnum, EffectMeta, EffectParam


class SpeechToSongType(EffectEnum):
    """CapCut International speech-to-song effects (effect_type=26, category=speech_to_song)."""

    # Free CapCut International effects
    Dan_gian = EffectMeta("Dân gian", False, "7413437147539164421", "7413437147539164421", "8dd8889045e6c065177df791ddb3dfb8", [])

    # Pro CapCut International effects
    Hiphop = EffectMeta("Hiphop", True, "7265258128797602305", "7265258128797602305", "8dd8889045e6c065177df791ddb3dfb8", [])
    Jazz = EffectMeta("Jazz", True, "7264410403688419841", "7264410403688419841", "8dd8889045e6c065177df791ddb3dfb8", [])
    R_B = EffectMeta("R & B.", True, "7258094688593252866", "7258094688593252866", "8dd8889045e6c065177df791ddb3dfb8", [])
    Raggae = EffectMeta("Raggae", True, "7264410302379201026", "7264410302379201026", "8dd8889045e6c065177df791ddb3dfb8", [])
