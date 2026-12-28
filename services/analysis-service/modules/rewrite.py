"""Turn-by-turn STAR coverage, filler/hedge diagnostics, and grounded answer rewrites.

Produces side-by-side Original vs. Improved rewrites for the weakest answers while
enforcing a strict anti-fabrication guard so rewrites never invent metrics, dollar
amounts, or percentages that were absent from the user's original transcript.
"""
from __future__ import annotations

import concurrent.futures
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

FILLER_RE = re.compile(r"\b(?:um+|uh+|like|you know|basically|actually)\b", re.I)
HEDGE_RE = re.compile(r"\b(?:sort of|kind of|i guess|maybe|thing|stuff|whatever|probably)\b", re.I)
_NUMBER_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")

_STAR_PATTERNS: Dict[str, re.Pattern] = {
    "situation": re.compile(
        r"\b(when|while|during|at my|previously|context|problem|issue|challenge|spike|outage|team had|needed to)\b",
        re.I,
    ),
    "task": re.compile(
        r"\b(task|goal|objective|responsible|assigned|asked to|had to|needed|owned|target|milestone)\b",
        re.I,
    ),
    "action": re.compile(
        r"\b(i built|i designed|i led|i fixed|i added|i implemented|i refactored|i profiled|i deployed|i analyzed|i wrote|i migrated|we built|we implemented|created|launched|shipped|optimized|automated)\b",
        re.I,
    ),
    "result": re.compile(
        r"(\b\d+(?:\.\d+)?\s*%|\b(reduced|improved|increased|cut|saved|achieved|resulted|dropped|grew|boosted|delivered|zero errors|faster|latency|revenue|users)\b)",
        re.I,
    ),
}

_REWRITE_PROMPT = """\
You are an executive communication coach rewriting a candidate's weak {scenario} answer.

Question asked: {question}
Original answer: {original}
Missing STAR elements: {missing_star}

Rewrite rules (strict):
1. Keep the rewrite concise (2-4 crisp sentences, under 95 words).
2. Remove filler words (um, uh, like, basically, you know) and weak hedges (sort of, kind of, I guess).
3. Organize clearly around Situation -> Action -> Result (if Result is missing, add a bracketed prompt like "[insert your measured outcome here]" instead of making up a number!).
4. NEVER invent metrics, percentages, dollar figures, user counts, or facts not present in the original answer.
5. Output ONLY valid JSON: {{"improved": "<rewritten answer>"}}
"""


def find_speech_issues(text: str) -> Dict[str, Any]:
    """Return exact filler and hedge spans plus counts for inline UI highlighting."""
    content = text or ""
    fillers = [m.group(0) for m in FILLER_RE.finditer(content)]
    hedges = [m.group(0) for m in HEDGE_RE.finditer(content)]
    return {
        "fillers": len(fillers),
        "filler_words": list(dict.fromkeys(w.lower() for w in fillers)),
        "hedges": len(hedges),
        "hedge_words": list(dict.fromkeys(w.lower() for w in hedges)),
    }


def detect_star_coverage(text: str) -> Dict[str, bool]:
    """Deterministic S/T/A/R indicator flags for turn-by-turn UI badges."""
    content = text or ""
    return {part: bool(pattern.search(content)) for part, pattern in _STAR_PATTERNS.items()}


def has_ungrounded_numbers(original: str, rewritten: str) -> bool:
    """Return True if the rewrite introduces numeric values absent from the original."""
    orig_nums = {tok.rstrip("%") for tok in _NUMBER_TOKEN_RE.findall(original or "")}
    new_nums = {tok.rstrip("%") for tok in _NUMBER_TOKEN_RE.findall(rewritten or "")}
    return any(num not in orig_nums for num in new_nums)


def _deterministic_polish(original: str, star_missing: List[str]) -> str:
    """Remove fillers/hedges cleanly without fabricating any new facts or numbers."""
    cleaned = FILLER_RE.sub("", original or "")
    cleaned = HEDGE_RE.sub("", cleaned)
    # Collapse leftover punctuation/whitespace artifacts from stripped fillers.
    cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r",\s*([.!?])", r"\1", cleaned)
    cleaned = re.sub(r"^[\s,]+", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    if cleaned and cleaned[-1] not in ".!?":
        cleaned += "."
    if "result" in star_missing:
        cleaned = (cleaned + " [Add one concrete outcome or metric here.]").strip()
    return cleaned


def _get_gemini_api_key() -> Optional[str]:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def _call_gemini_rewrite(prompt: str) -> Optional[str]:
    key = _get_gemini_api_key()
    if not key:
        return None
    preferred = os.environ.get("GEMINI_INSIGHT_MODEL", "gemini-2.5-flash")
    candidates = [preferred, "gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    seen = set()
    try:
        from google import genai
        from google.genai import types as genai_types

        client = genai.Client(api_key=key)
        for model_name in candidates:
            if model_name in seen:
                continue
            seen.add(model_name)
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=0.2,
                        max_output_tokens=256,
                        response_mime_type="application/json",
                    ),
                )
                if resp and resp.text:
                    cleaned = re.sub(r"```(?:json)?\s*", "", resp.text).strip().rstrip("`").strip()
                    data = json.loads(cleaned)
                    improved = str(data.get("improved") or "").strip()
                    if improved:
                        return improved
            except Exception as exc:
                logger.warning("[rewrite] model %s failed: %s", model_name, exc)
                continue
    except Exception as exc:
        logger.warning("[rewrite] Gemini client unavailable: %s", exc)
    return None


def rewrite_turn(
    scenario: str,
    turn: Dict[str, Any],
) -> Dict[str, Any]:
    """Generate a single grounded Before/After rewrite for a turn."""
    original = str(turn.get("answer") or "").strip()
    question = str(turn.get("question") or "").strip() or "(opening / free response)"
    star = turn.get("star_coverage") or detect_star_coverage(original)
    star_missing = [part for part, ok in star.items() if not ok]
    issues = find_speech_issues(original)

    improved: Optional[str] = None
    generated_by = "deterministic_cleanup"
    guard_rejected = False

    if _get_gemini_api_key() and len(original.split()) >= 5:
        prompt = _REWRITE_PROMPT.format(
            scenario=scenario,
            question=question[:300],
            original=original[:900],
            missing_star=", ".join(star_missing) or "none",
        )
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                candidate = pool.submit(_call_gemini_rewrite, prompt).result(timeout=15)
        except Exception:
            candidate = None

        if candidate:
            if has_ungrounded_numbers(original, candidate):
                logger.warning("[rewrite] rejected LLM rewrite with ungrounded numbers; using deterministic cleanup")
                guard_rejected = True
            else:
                improved = candidate
                generated_by = "gemini"

    if not improved:
        improved = _deterministic_polish(original, star_missing)

    after_issues = find_speech_issues(improved)
    return {
        "turn_index": int(turn.get("turn_index", 0)),
        "question": question,
        "original": original,
        "improved": improved,
        "original_score": float(turn.get("score", 0.0)),
        "fillers_removed": max(0, issues["fillers"] - after_issues["fillers"]),
        "hedges_removed": max(0, issues["hedges"] - after_issues["hedges"]),
        "filler_words": issues["filler_words"],
        "hedge_words": issues["hedge_words"],
        "star_missing": star_missing,
        "guard_rejected_fabrication": guard_rejected,
        "generated_by": generated_by,
    }


def rewrite_weak_answers(
    scenario: str,
    turn_scores: List[Dict[str, Any]],
    max_rewrites: int = 2,
) -> List[Dict[str, Any]]:
    """Select the weakest answers (low score, fillers, or missing STAR) and rewrite them."""
    if not turn_scores or max_rewrites <= 0:
        return []

    candidates = []
    for turn in turn_scores:
        answer = str(turn.get("answer") or "").strip()
        if not answer or len(answer.split()) < 4:
            continue
        score = float(turn.get("score", 0.7))
        fillers = int(turn.get("fillers", 0) or 0)
        star = turn.get("star_coverage") or {}
        missing_star = sum(1 for ok in star.values() if not ok)
        # Only rewrite turns with concrete room to improve.
        if score < 0.85 or fillers >= 2 or missing_star >= 2:
            candidates.append(turn)

    candidates.sort(key=lambda t: (float(t.get("score", 1.0)), -int(t.get("fillers", 0) or 0)))
    return [rewrite_turn(scenario, t) for t in candidates[:max_rewrites]]
