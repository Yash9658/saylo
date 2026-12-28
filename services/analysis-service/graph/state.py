"""
LangGraph state schema for the analysis pipeline.
All nodes read from and write into this shared TypedDict.
"""

from __future__ import annotations

from typing import Annotated, Any, Dict, List, Optional
import operator
from typing_extensions import TypedDict


class AnalysisState(TypedDict, total=False):
    # ── Inputs ─────────────────────────────────────────────────────────────────
    scenario: str
    context: Dict[str, Any]
    transcript: List[Dict[str, Any]]   # [{speaker, text, ts}, ...]
    user_text: str                      # concatenated user turns
    full_text: str                      # full labelled transcript
    audio_b64: Optional[str]
    audio_sample_rate: int
    video_frames_b64: Optional[List[str]]
    vision_metrics: Optional[Dict[str, Any]]  # client-computed MediaPipe summary scores
    prior_weaknesses: List[str]               # recurring weaknesses from prior sessions

    # ── Module outputs ─────────────────────────────────────────────────────────
    speech: Dict[str, Any]
    nlp: Dict[str, Any]
    alignment: Dict[str, Any]
    voice: Dict[str, Any]
    vision: Dict[str, Any]
    emotion: Dict[str, Any]            # text emotion

    # ── Aggregated ─────────────────────────────────────────────────────────────
    confidence: float
    degraded_modules: List[str]
    insights: Dict[str, Any]           # strengths, weaknesses, suggestions, coaching_note
    insight_critic: Dict[str, Any]     # passed, score, weakest_dimension, issues
    insight_attempts: int
    critic_feedback: Optional[str]
    rewrites: List[Dict[str, Any]]     # grounded Before/After rewrites for weakest turns
    jobs: List[Dict[str, Any]]

    # ── Metadata ───────────────────────────────────────────────────────────────
    errors: Annotated[List[str], operator.add]
    scoring_version: str
