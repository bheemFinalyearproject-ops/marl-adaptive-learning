"""Block 2: Preprocessing & Feature Engineering Module.

Transforms raw student interaction logs and mastery records into normalized
feature vectors and discrete Markov state keys for the MARL engine.
"""
from typing import Dict, Tuple
from learning.models import StudentMastery


def _clip01(value: float) -> float:
    return round(max(0.0, min(1.0, float(value))), 4)


def compute_mastery_band(mastery_score: float) -> str:
    if mastery_score < 45:
        return "novice"
    if mastery_score < 72:
        return "developing"
    return "proficient"


def compute_engagement_band(engagement_score: float) -> str:
    if engagement_score < 48:
        return "low"
    if engagement_score < 76:
        return "moderate"
    return "high"


def encode_state(mastery: StudentMastery) -> Tuple[str, Dict[str, float]]:
    """Build normalized feature vector and discrete RL state representation."""
    attempts = max(1, mastery.attempts_count)
    accuracy_norm = _clip01(mastery.accuracy_rate / 100.0)
    knowledge_norm = _clip01(mastery.mastery_score / 100.0)
    engagement_norm = _clip01(mastery.engagement_score / 100.0)
    collab_norm = _clip01(mastery.collaboration_score / 100.0)
    # Optimal response pace around 12–35 seconds; slower gently decays speed_norm
    speed_norm = _clip01(1.0 - max(0.0, mastery.avg_response_seconds - 10.0) / 80.0)
    hint_dependency = _clip01(mastery.hints_used / attempts)
    streak_norm = _clip01(mastery.streak_count / 8.0)

    mastery_band = compute_mastery_band(mastery.mastery_score)
    engagement_band = compute_engagement_band(mastery.engagement_score)
    trend = mastery.trend or "steady"

    # Subject-agnostic generalized state + subject context metadata
    state_key = f"{mastery.subject.code}|{mastery_band}|{engagement_band}|{trend}"

    features = {
        "knowledge_norm": knowledge_norm,
        "accuracy_norm": accuracy_norm,
        "speed_norm": speed_norm,
        "engagement_norm": engagement_norm,
        "collaboration_norm": collab_norm,
        "hint_dependency": hint_dependency,
        "streak_norm": streak_norm,
        "mastery_band": mastery_band,
        "engagement_band": engagement_band,
        "trend": trend,
    }
    return state_key, features


def clean_response_time(seconds: float) -> float:
    """Outlier clipping for noisy client response times."""
    try:
        val = float(seconds)
    except (TypeError, ValueError):
        return 20.0
    return round(max(1.5, min(300.0, val)), 2)
