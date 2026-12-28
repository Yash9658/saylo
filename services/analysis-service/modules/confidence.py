from typing import Any, Dict, List, Optional
import math

# Base weights when all five modalities are available and healthy.
BASE_WEIGHTS: Dict[str, float] = {
    "speech": 0.20,
    "nlp": 0.30,
    "alignment": 0.20,
    "voice": 0.15,
    "vision": 0.15,
}


def _safe_unit_float(v: Any) -> Optional[float]:
    try:
        val = float(v)
        if math.isnan(val) or math.isinf(val):
            return None
        return max(0.0, min(1.0, val))
    except (TypeError, ValueError):
        return None


def compute_confidence(
    speech: Dict[str, Any],
    nlp: Dict[str, Any],
    alignment: Dict[str, Any],
    vision: Optional[Dict[str, Any]] = None,
    voice: Optional[Dict[str, Any]] = None,
) -> float:
    """Compute overall confidence using only available, non-errored modalities.

    Weights are dynamically re-normalized so unavailable optional signals
    (such as stubbed/missing vision or missing audio) never inject a fake
    constant 0.70 score into the composite index.
    """
    candidates: List[tuple[str, Optional[float]]] = []

    speech_data = speech or {}
    if not speech_data.get("error"):
        candidates.append(("speech", _safe_unit_float(speech_data.get("score"))))

    nlp_data = nlp or {}
    if not nlp_data.get("error"):
        candidates.append(("nlp", _safe_unit_float(nlp_data.get("score"))))

    alignment_data = alignment or {}
    if not alignment_data.get("error"):
        candidates.append(("alignment", _safe_unit_float(alignment_data.get("score"))))

    voice_data = voice or {}
    if voice_data.get("available", False) and not voice_data.get("error"):
        candidates.append(("voice", _safe_unit_float(voice_data.get("confidence_score"))))

    vision_data = vision or {}
    if vision_data.get("available", False) and not vision_data.get("error"):
        candidates.append(("vision", _safe_unit_float(vision_data.get("score"))))

    active = [(name, val) for name, val in candidates if val is not None]
    if not active:
        return 0.0

    total_weight = sum(BASE_WEIGHTS[name] for name, _ in active)
    if total_weight <= 0:
        return 0.0

    weighted = sum((BASE_WEIGHTS[name] / total_weight) * val for name, val in active)
    if math.isnan(weighted) or math.isinf(weighted):
        return 0.0
    return round(max(0.0, min(weighted, 1.0)), 3)


def list_degraded_modules(
    speech: Optional[Dict[str, Any]] = None,
    nlp: Optional[Dict[str, Any]] = None,
    alignment: Optional[Dict[str, Any]] = None,
    voice: Optional[Dict[str, Any]] = None,
    vision: Optional[Dict[str, Any]] = None,
    emotion: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Report modalities that errored or were unavailable for transparent scoring."""
    degraded: List[str] = []
    for name, data in (("speech", speech), ("nlp", nlp), ("alignment", alignment)):
        if not data:
            degraded.append(f"{name}:missing")
        elif data.get("error"):
            degraded.append(f"{name}:error")
    for name, data in (("voice", voice), ("vision", vision), ("emotion", emotion)):
        if not data:
            degraded.append(f"{name}:unavailable")
        elif data.get("error"):
            degraded.append(f"{name}:error")
        elif not data.get("available", False):
            reason = str(data.get("reason") or "unavailable")
            degraded.append(f"{name}:{reason}")
    return degraded
