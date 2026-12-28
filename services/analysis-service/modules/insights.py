"""
LLM-powered insight agent using Google Gemini Flash with critic verification.

Fallback chain:
  1. Gemini Flash (google-genai / legacy google-generativeai, GEMINI_API_KEY or GOOGLE_API_KEY)
  2. Score-grounded rule-based fallback referencing the weakest available dimension
"""

from __future__ import annotations

import concurrent.futures
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────────

BANNED_GENERIC_PHRASES = (
    "great job",
    "good job",
    "nice job",
    "needs improvement",
    "keep up the good work",
    "well done overall",
)

DIMENSION_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "speech": ("filler", "pace", "wpm", "pause", "delivery", "speech", "rushed", "slow", "cadence", "word"),
    "nlp": ("star", "structure", "clarity", "relevance", "concise", "example", "rambling", "answer", "organize"),
    "alignment": ("signal", "metric", "impact", "alignment", "role", "missing", "outcome", "result", "scenario", "quantif"),
    "voice": ("voice", "tone", "pitch", "energy", "monotone", "vocal", "expressive", "dominance", "arousal"),
    "vision": ("eye contact", "posture", "camera", "body language", "vision", "gaze"),
}

_FABRICATED_WPM_RE = re.compile(r"\b\d{2,3}\s*wpm\b", re.IGNORECASE)

# ── Prompt template ────────────────────────────────────────────────────────────

_INSIGHT_PROMPT = """\
You are an expert communication coach analysing a {scenario} practice session.

## Session Scores
- Overall confidence: {confidence:.0%}
- Speech: WPM={wpm}, fillers={fillers}, score={speech_score:.0%}
- NLP: clarity={clarity:.0%}, structure={structure:.0%}, relevance={relevance:.0%}
- Alignment: matched signals={matched}, missing signals={missing}
- Voice: {voice_summary}
- Emotional tone: dominant={dominant_emotion}
{memory_block}{critic_block}
## Transcript Excerpt (last ~200 words of user speech)
{transcript_excerpt}

## Your Task
Write concise, specific, actionable feedback. Output ONLY valid JSON with exactly these keys:
{{
  "strengths": ["<strength 1>", "<strength 2>"],
  "weaknesses": ["<weakness 1>", "<weakness 2>"],
  "suggestions": ["<suggestion 1>", "<suggestion 2>", "<suggestion 3>"],
  "coaching_note": "<2-3 sentence personalised paragraph addressing the candidate directly>"
}}

Rules:
- strengths/weaknesses: 2-3 items max, each under 12 words, SPECIFIC to their scores
- suggestions: 2-4 actionable items, each starting with a verb
- coaching_note: warm but honest, reference their actual performance
- Do NOT claim a numeric WPM value when WPM is listed as unavailable
- Do NOT use generic phrases like "great job" or "needs improvement"
- Do NOT output anything outside the JSON
"""


def _get_gemini_api_key() -> Optional[str]:
    """Accept either GEMINI_API_KEY or GOOGLE_API_KEY."""
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def _build_prompt(
    scenario: str,
    speech: Dict[str, Any],
    nlp: Dict[str, Any],
    alignment: Dict[str, Any],
    voice: Dict[str, Any],
    emotion: Dict[str, Any],
    confidence: float,
    transcript_excerpt: str,
    prior_weaknesses: Optional[List[str]] = None,
    critic_feedback: Optional[str] = None,
) -> str:
    voice_summary = (
        f"arousal={voice.get('arousal', 0.6):.0%}, dominance={voice.get('dominance', 0.55):.0%}, valence={voice.get('valence', 0.55):.0%}"
        if (voice or {}).get("available", False)
        else "unavailable (no audio analyzed)"
    )
    memory_items = [w.strip() for w in (prior_weaknesses or []) if isinstance(w, str) and w.strip()]
    memory_block = ""
    if memory_items:
        joined = "; ".join(memory_items[:3])
        memory_block = (
            f"\n## Recurring Weaknesses From Previous Sessions\n"
            f"- {joined}\n"
            f"(Acknowledge progress or persistence on these recurring habits in coaching_note.)\n"
        )

    critic_block = ""
    if critic_feedback and critic_feedback.strip():
        critic_block = (
            f"\n## Revision Required (Critic Feedback on Previous Draft)\n"
            f"{critic_feedback.strip()}\n"
            f"Fix every issue listed above in this revised JSON.\n"
        )

    return _INSIGHT_PROMPT.format(
        scenario=scenario,
        confidence=confidence,
        wpm=(f"{speech['wpm_estimate']:.0f}" if speech.get("wpm_estimate") is not None else "unavailable (no measured speech timing)"),
        fillers=speech.get("fillers", 0),
        speech_score=speech.get("score", 0.7),
        clarity=nlp.get("clarity", 0.7),
        structure=nlp.get("structure", 0.7),
        relevance=nlp.get("relevance", 0.7),
        matched=", ".join(alignment.get("matchedSignals", [])) or "none",
        missing=", ".join(alignment.get("missingSignals", [])) or "none",
        voice_summary=voice_summary,
        dominant_emotion=emotion.get("dominant_emotion", "neutral"),
        memory_block=memory_block,
        critic_block=critic_block,
        transcript_excerpt=transcript_excerpt[:900],
    )


def _call_gemini(prompt: str) -> Optional[str]:
    """Call Gemini Flash via google-genai (v1) or legacy google-generativeai."""
    key = _get_gemini_api_key()
    if not key:
        logger.warning("[insights] GEMINI_API_KEY/GOOGLE_API_KEY not found — skipping AI coach")
        return None

    preferred_model = os.environ.get("GEMINI_INSIGHT_MODEL", "gemini-2.5-flash")
    candidates = [preferred_model, "gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-pro"]
    seen = set()

    # Priority 1: New official google-genai SDK
    try:
        from google import genai
        from google.genai import types as genai_types

        client = genai.Client(api_key=key)
        for m_name in candidates:
            if m_name in seen:
                continue
            seen.add(m_name)
            try:
                response = client.models.generate_content(
                    model=m_name,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=0.3,
                        max_output_tokens=512,
                        response_mime_type="application/json",
                    ),
                )
                if response and response.text:
                    logger.info("[insights] generated coaching insights using %s (google-genai)", m_name)
                    return response.text
            except Exception as inner_exc:
                logger.warning("[insights] model %s failed: %s", m_name, inner_exc)
                continue
        return None
    except ImportError:
        pass
    except Exception as exc:
        logger.warning("[insights] google-genai client failed: %s", exc)

    # Priority 2: Fallback to google-generativeai if installed
    try:
        import google.generativeai as legacy_genai

        legacy_genai.configure(api_key=key)
        for m_name in candidates:
            try:
                model = legacy_genai.GenerativeModel(
                    model_name=m_name,
                    generation_config={"temperature": 0.4, "max_output_tokens": 512},
                )
                response = model.generate_content(prompt)
                if response and response.text:
                    logger.info("[insights] generated coaching insights using %s (legacy genai)", m_name)
                    return response.text
            except Exception as inner_exc:
                logger.warning("[insights] legacy model %s failed: %s", m_name, inner_exc)
                continue
        return None
    except Exception as exc:
        logger.warning("[insights] Gemini call failed: %s", exc)
        return None


def _parse_json(text: str) -> Optional[Dict[str, Any]]:
    """Extract JSON from LLM output (handles markdown code fences)."""
    cleaned = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    logger.warning("[insights] could not parse LLM JSON output. Raw (first 300 chars): %s", repr(text[:300]))
    return None


def find_weakest_dimension(
    speech: Dict[str, Any],
    nlp: Dict[str, Any],
    alignment: Dict[str, Any],
    voice: Optional[Dict[str, Any]] = None,
    vision: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[str], Optional[float]]:
    """Identify the lowest-scoring available, non-errored modality."""
    scores: List[Tuple[str, float]] = []
    for name, data, key in (
        ("speech", speech, "score"),
        ("nlp", nlp, "score"),
        ("alignment", alignment, "score"),
    ):
        if data and not data.get("error") and isinstance(data.get(key), (int, float)):
            scores.append((name, float(data[key])))
    if voice and voice.get("available") and not voice.get("error") and isinstance(voice.get("confidence_score"), (int, float)):
        scores.append(("voice", float(voice["confidence_score"])))
    if vision and vision.get("available") and not vision.get("error") and isinstance(vision.get("score"), (int, float)):
        scores.append(("vision", float(vision["score"])))

    if not scores:
        return None, None
    return min(scores, key=lambda pair: pair[1])


def _dimension_fallback_guidance(dim: Optional[str], speech: Dict[str, Any], nlp: Dict[str, Any], alignment: Dict[str, Any]) -> Tuple[str, str]:
    if dim == "speech":
        fillers = int(speech.get("fillers", 0) or 0)
        if fillers > 2:
            return (
                f"Speech delivery lost punch with {fillers} filler words.",
                "Pause silently for one beat instead of using filler words.",
            )
        return (
            "Speech delivery pacing and fluency fell below target.",
            "Practice concise sentences and pause briefly between key points.",
        )
    if dim == "nlp":
        return (
            "Answer structure and clarity lacked tight organization.",
            "Frame each response using STAR (Situation, Task, Action, Result).",
        )
    if dim == "alignment":
        missing = alignment.get("missingSignals") or []
        detail = f" ({', '.join(missing[:2])})" if missing else ""
        return (
            f"Missing key scenario signals{detail} weakened role alignment.",
            "Include measurable impact and explicit outcomes tied to the role.",
        )
    if dim == "voice":
        return (
            "Vocal tone and energy sounded flatter than ideal.",
            "Vary pitch and emphasize key verbs and numbers when speaking.",
        )
    if dim == "vision":
        return (
            "Camera eye contact and posture stability dipped during delivery.",
            "Keep gaze near the webcam lens and maintain upright posture.",
        )
    return (
        "Response lacked concrete supporting evidence.",
        "Add one quantified outcome to anchor your main point.",
    )


def _rule_based_fallback(
    scenario: str,
    nlp: Dict[str, Any],
    alignment: Dict[str, Any],
    speech: Dict[str, Any],
    confidence: float,
    voice: Optional[Dict[str, Any]] = None,
    vision: Optional[Dict[str, Any]] = None,
    prior_weaknesses: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Score-grounded fallback used when no LLM is available or revision retries run out."""
    strengths: List[str] = list(nlp.get("strengths", []))
    weaknesses: List[str] = list(nlp.get("weaknesses", []))
    suggestions: List[str] = list(nlp.get("suggestions", []))

    weak_dim, weak_score = find_weakest_dimension(speech, nlp, alignment, voice, vision)

    if speech.get("score", 0) >= 0.80:
        strengths.append("Clean, well-paced delivery with few filler words.")
    elif speech.get("fillers", 0) > 5:
        weaknesses.append("Frequent filler words reduced delivery impact.")
        suggestions.append("Replace filler words with deliberate pauses.")

    if alignment.get("score", 0) >= 0.80:
        strengths.append("Answer addressed the key signals for this scenario.")

    if weak_dim is not None and weak_score is not None and weak_score < 0.70:
        weak_msg, sugg_msg = _dimension_fallback_guidance(weak_dim, speech, nlp, alignment)
        if weak_msg not in weaknesses:
            weaknesses.insert(0, weak_msg)
        if sugg_msg not in suggestions:
            suggestions.insert(0, sugg_msg)

    if not strengths:
        strengths.append("Completed the practice turn with clear intent.")
    if not suggestions:
        suggestions.append("Add one concrete metric to strengthen your next answer.")

    note_parts = [f"You scored {confidence:.0%} overall in this {scenario.lower()} session."]
    if weak_dim is not None and weak_score is not None:
        note_parts.append(f"Your lowest area was {weak_dim} ({weak_score:.0%}), so focus your next rep there first.")
    elif confidence < 0.70:
        note_parts.append("Focus on adding concrete examples and measurable impact to your answers.")

    memory_items = [w.strip() for w in (prior_weaknesses or []) if isinstance(w, str) and w.strip()]
    if memory_items:
        note_parts.append(f"Also revisit your recurring focus area from earlier sessions: {memory_items[0]}")

    return {
        "strengths": strengths[:3],
        "weaknesses": weaknesses[:3],
        "suggestions": suggestions[:4],
        "coaching_note": " ".join(note_parts),
        "generated_by": "rule_based_fallback",
    }


def critique_insights(
    insights: Dict[str, Any],
    speech: Dict[str, Any],
    nlp: Dict[str, Any],
    alignment: Dict[str, Any],
    voice: Optional[Dict[str, Any]] = None,
    vision: Optional[Dict[str, Any]] = None,
    prior_weaknesses: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Deterministic critic verifying schema, grounding, honesty, and anti-fluff quality."""
    issues: List[str] = []
    data = insights or {}

    strengths = [s for s in (data.get("strengths") or []) if isinstance(s, str) and s.strip()]
    weaknesses = [w for w in (data.get("weaknesses") or []) if isinstance(w, str) and w.strip()]
    suggestions = [s for s in (data.get("suggestions") or []) if isinstance(s, str) and s.strip()]
    note = str(data.get("coaching_note") or "").strip()

    if not strengths:
        issues.append("missing_strengths: include at least 1 specific strength.")
    if not suggestions:
        issues.append("missing_suggestions: include at least 1 actionable suggestion.")
    if len(note) < 35:
        issues.append("weak_coaching_note: write 2-3 specific sentences addressing the user.")

    combined = " ".join([*strengths, *weaknesses, *suggestions, note]).lower()

    # 1. Anti-generic fluff check
    for phrase in BANNED_GENERIC_PHRASES:
        if phrase in combined:
            issues.append(f"generic_phrase: avoid '{phrase}'; cite actual scores or signals.")
            break

    # 2. Grounding against weakest available dimension
    weak_dim, weak_score = find_weakest_dimension(speech, nlp, alignment, voice, vision)
    if weak_dim is not None and weak_score is not None and weak_score < 0.70:
        if not weaknesses:
            issues.append(f"missing_weaknesses: {weak_dim} scored {weak_score:.0%}, so name it explicitly.")
        dim_kws = DIMENSION_KEYWORDS.get(weak_dim, ())
        feedback_text = " ".join([*weaknesses, *suggestions, note]).lower()
        if dim_kws and not any(kw in feedback_text for kw in dim_kws):
            issues.append(
                f"ungrounded_weakness: lowest dimension is '{weak_dim}' ({weak_score:.0%}) "
                f"but feedback does not mention it."
            )

    # 3. Pace honesty check — never invent numeric WPM when speech timing is absent
    if speech is not None and speech.get("pace_available") is False:
        if _FABRICATED_WPM_RE.search(combined):
            issues.append("fabricated_wpm: pace_available is False; do not cite a numeric WPM.")

    # 4. Cross-session memory check
    memory_items = [w.strip().lower() for w in (prior_weaknesses or []) if isinstance(w, str) and w.strip()]
    if memory_items:
        memory_ack = any(
            token in combined
            for token in ("previous", "earlier", "recurring", "prior", "last session", "again", "progress")
        )
        if not memory_ack:
            issues.append(
                "missing_memory_reference: acknowledge the user's recurring weakness from prior sessions."
            )

    passed = len(issues) == 0
    score = round(max(0.0, 1.0 - (len(issues) * 0.25)), 2)
    return {
        "passed": passed,
        "score": score,
        "weakest_dimension": weak_dim,
        "weakest_score": round(weak_score, 3) if weak_score is not None else None,
        "issues": issues,
    }


def generate_insights(
    scenario: str,
    speech: Dict[str, Any],
    nlp: Dict[str, Any],
    alignment: Dict[str, Any],
    voice: Dict[str, Any],
    emotion: Dict[str, Any],
    confidence: float,
    user_text: str,
    prior_weaknesses: Optional[List[str]] = None,
    critic_feedback: Optional[str] = None,
    vision: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate personalised coaching insights (Gemini Flash → score-grounded fallback)."""
    words = user_text.split()
    excerpt = " ".join(words[-200:]) if len(words) > 200 else user_text

    prompt = _build_prompt(
        scenario,
        speech,
        nlp,
        alignment,
        voice,
        emotion,
        confidence,
        excerpt,
        prior_weaknesses=prior_weaknesses,
        critic_feedback=critic_feedback,
    )

    raw: Optional[str] = None
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(_call_gemini, prompt)
            raw = fut.result(timeout=25)
    except concurrent.futures.TimeoutError:
        logger.warning("[insights] Gemini call timed out after 25s — using rule-based fallback")
    except Exception as exc:
        logger.warning("[insights] Gemini call raised: %s", exc)

    if raw:
        parsed = _parse_json(raw)
        if parsed and all(k in parsed for k in ("strengths", "weaknesses", "suggestions", "coaching_note")):
            parsed["generated_by"] = "gemini"
            logger.info("[insights] generated by Gemini Flash")
            return parsed
        logger.warning("[insights] LLM output did not parse cleanly — falling back")

    logger.info("[insights] using rule-based fallback")
    return _rule_based_fallback(
        scenario,
        nlp,
        alignment,
        speech,
        confidence,
        voice=voice,
        vision=vision,
        prior_weaknesses=prior_weaknesses,
    )
