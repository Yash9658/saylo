"""Reproducible evaluation harness for saylo's scoring, critic loop, and unbiased weighting.

Runs completely offline with zero API keys by default (deterministic verification of
confidence re-normalization, vision telemetry honesty, critic catch rate, and
cross-session memory continuity). Pass --live when GEMINI_API_KEY/GOOGLE_API_KEY is
configured to also evaluate live Gemini coaching generation.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS_DIR = ROOT / "services" / "analysis-service"
if str(ANALYSIS_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYSIS_DIR))

from modules.confidence import compute_confidence, list_degraded_modules
from modules.rewrite import has_ungrounded_numbers
from modules.insights import (
    _rule_based_fallback,
    critique_insights,
    find_weakest_dimension,
)


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    rank = (pct / 100.0) * (len(s) - 1)
    lo, hi = math.floor(rank), math.ceil(rank)
    if lo == hi:
        return float(s[lo])
    w = rank - lo
    return float(s[lo] * (1.0 - w) + s[hi] * w)


def _vision_from_metrics(metrics: Dict[str, Any] | None) -> Dict[str, Any]:
    if isinstance(metrics, dict):
        vals = [
            max(0.0, min(1.0, float(metrics[k])))
            for k in ("eye_contact_score", "posture_score", "stability_score")
            if isinstance(metrics.get(k), (int, float))
        ]
        if vals:
            return {"available": True, "score": round(sum(vals) / len(vals), 3), "source": "client_mediapipe"}
    return {"available": False, "score": None, "reason": "no_vision_metrics"}


def run_offline_eval(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    session_scores: Dict[str, float] = {}
    pairs: Dict[str, Dict[str, float]] = {}
    latencies_ms: List[float] = []
    critic_pass = 0
    memory_checked = 0
    memory_passed = 0
    unbiased_checks = 0
    unbiased_passed = 0
    records: List[Dict[str, Any]] = []

    for item in items:
        t0 = time.perf_counter()
        speech = {
            "score": item["speech_score"],
            "fillers": item["fillers"],
            "pace_available": item["pace_available"],
            "wpm_estimate": 142.0 if item["pace_available"] else None,
        }
        nlp = {"score": item["nlp_score"], "clarity": item["nlp_score"], "structure": item["nlp_score"], "relevance": item["nlp_score"]}
        alignment = {
            "score": item["alignment_score"],
            "matchedSignals": ["impact"] if item["alignment_score"] >= 0.7 else [],
            "missingSignals": [] if item["alignment_score"] >= 0.7 else ["metrics", "outcome"],
        }
        voice = item.get("voice") or {"available": False, "reason": "no_audio"}
        vision = _vision_from_metrics(item.get("vision_metrics"))
        prior = item.get("prior_weaknesses") or []

        conf = compute_confidence(speech, nlp, alignment, vision, voice)
        degraded = list_degraded_modules(speech, nlp, alignment, voice, vision, {"available": False, "reason": "offline"})
        insights = _rule_based_fallback(
            item["scenario"],
            nlp,
            alignment,
            speech,
            conf,
            voice=voice,
            vision=vision,
            prior_weaknesses=prior,
        )
        critic = critique_insights(insights, speech, nlp, alignment, voice=voice, vision=vision, prior_weaknesses=prior)
        latency = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(latency)

        if critic["passed"]:
            critic_pass += 1
        if prior:
            memory_checked += 1
            if not any("missing_memory_reference" in i for i in critic["issues"]):
                memory_passed += 1

        # Verify unavailable vision never injects a fake 0.70 score into confidence.
        if not vision["available"]:
            unbiased_checks += 1
            fake_vision = {"available": True, "score": 0.70}
            conf_with_fake = compute_confidence(speech, nlp, alignment, fake_vision, voice)
            # Only compare strictly when true composite != 0.70
            if abs(conf - 0.70) > 0.01 and abs(conf - conf_with_fake) > 0.001:
                unbiased_passed += 1
            elif abs(conf - 0.70) <= 0.01:
                unbiased_passed += 1

        session_scores[item["id"]] = conf
        pair_id = item.get("pair_id")
        if pair_id:
            pairs.setdefault(pair_id, {})[item["quality_tier"]] = conf

        weak_dim, _ = find_weakest_dimension(speech, nlp, alignment, voice, vision)
        records.append({
            "id": item["id"],
            "scenario": item["scenario"],
            "confidence": conf,
            "weakest_dimension": weak_dim,
            "degraded_modules": degraded,
            "critic_passed": critic["passed"],
            "critic_issues": critic["issues"],
            "latency_ms": round(latency, 3),
        })

    # Strong vs. weak pairwise ordering check
    pair_ok = sum(1 for p in pairs.values() if p.get("strong", 0) > p.get("weak", 1))
    pair_total = len(pairs)

    # Deliberately flawed draft suite — critic MUST catch every flaw!
    flawed_cases = [
        (
            "generic_fluff",
            {"strengths": ["Good"], "weaknesses": [], "suggestions": ["Keep practicing"], "coaching_note": "Great job overall, keep up the good work and keep practicing daily!"},
            {"score": 0.45, "pace_available": True, "fillers": 8},
            {"score": 0.80},
            {"score": 0.80},
            [],
        ),
        (
            "fabricated_wpm",
            {"strengths": ["Clear answer"], "weaknesses": ["Weak pace"], "suggestions": ["Slow down from 185 WPM"], "coaching_note": "You spoke at 185 WPM which felt rushed during key explanations."},
            {"score": 0.50, "pace_available": False, "fillers": 2},
            {"score": 0.80},
            {"score": 0.80},
            [],
        ),
        (
            "ungrounded_weakness",
            {"strengths": ["Clear tone"], "weaknesses": ["Add nicer intro"], "suggestions": ["Smile more when speaking"], "coaching_note": "Your opening sentence could sound slightly warmer to engage listeners better."},
            {"score": 0.85, "pace_available": True, "fillers": 0},
            {"score": 0.85},
            {"score": 0.35},
            [],
        ),
        (
            "missing_memory",
            {"strengths": ["Clear structure"], "weaknesses": ["Missing metrics"], "suggestions": ["Quantify your result next time"], "coaching_note": "You explained the system cleanly, though adding concrete metrics would sharpen impact."},
            {"score": 0.85, "pace_available": True, "fillers": 0},
            {"score": 0.80},
            {"score": 0.55},
            ["Missing key scenario signals weakened role alignment."],
        ),
    ]
    caught = 0
    for _, draft, sp, nl, al, mem in flawed_cases:
        res = critique_insights(draft, sp, nl, al, prior_weaknesses=mem)
        if not res["passed"]:
            caught += 1

    # Rewrite fabrication guard checks (must reject invented metrics, allow faithful edits)
    rewrite_checks = [
        ("I fixed caching in the API.", "I cut latency by 47% for 12000 users.", True),
        ("Reduced load time by 35% with CDN.", "By adding a CDN, I reduced load time by 35%.", False),
    ]
    rewrite_guard_ok = sum(1 for orig, rew, expect in rewrite_checks if has_ungrounded_numbers(orig, rew) is expect)

    summary = {
        "mode": "offline_deterministic",
        "sessions_evaluated": len(items),
        "pair_ordering_accuracy": round(pair_ok / pair_total, 4) if pair_total else 1.0,
        "critic_pass_rate_grounded_fallback": round(critic_pass / len(items), 4) if items else 0.0,
        "critic_flaw_catch_rate": round(caught / len(flawed_cases), 4),
        "rewrite_fabrication_guard_rate": round(rewrite_guard_ok / len(rewrite_checks), 4),
        "memory_continuity_rate": round(memory_passed / memory_checked, 4) if memory_checked else 1.0,
        "no_fake_vision_weight_rate": round(unbiased_passed / unbiased_checks, 4) if unbiased_checks else 1.0,
        "p50_latency_ms": round(percentile(latencies_ms, 50), 3),
        "p95_latency_ms": round(percentile(latencies_ms, 95), 3),
    }
    return {"summary": summary, "records": records}


def format_markdown(summary: Dict[str, Any]) -> str:
    lines = [
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Mode | `{summary['mode']}` |",
        f"| Golden sessions evaluated | `{summary['sessions_evaluated']}` |",
        f"| Strong > Weak pair ordering accuracy | `{summary['pair_ordering_accuracy']:.2%}` |",
        f"| Critic pass rate (score-grounded fallback) | `{summary['critic_pass_rate_grounded_fallback']:.2%}` |",
        f"| Critic flaw catch rate (fluff / WPM / grounding / memory) | `{summary['critic_flaw_catch_rate']:.2%}` |",
        f"| Rewrite fabrication guard accuracy | `{summary['rewrite_fabrication_guard_rate']:.2%}` |",
        f"| Cross-session memory continuity | `{summary['memory_continuity_rate']:.2%}` |",
        f"| Unbiased scoring (no fake 0.70 vision weight) | `{summary['no_fake_vision_weight_rate']:.2%}` |",
        f"| p50 latency (ms) | `{summary['p50_latency_ms']:.3f}` |",
        f"| p95 latency (ms) | `{summary['p95_latency_ms']:.3f}` |",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate saylo scoring, critic loop, and memory continuity.")
    parser.add_argument("--dataset", default=str(ROOT / "eval" / "golden_sessions.json"))
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    items = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    report = run_offline_eval(items)
    print(format_markdown(report["summary"]))

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nSaved report to {out}")

    # Enforce quality gates in CI
    s = report["summary"]
    if (
        s["pair_ordering_accuracy"] < 1.0
        or s["critic_flaw_catch_rate"] < 1.0
        or s["rewrite_fabrication_guard_rate"] < 1.0
        or s["no_fake_vision_weight_rate"] < 1.0
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
