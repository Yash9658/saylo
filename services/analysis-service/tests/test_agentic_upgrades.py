"""Unit tests for unbiased scoring, vision telemetry, critic loop, and cross-session memory."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.confidence import compute_confidence, list_degraded_modules
from modules.insights import _build_prompt, _rule_based_fallback, critique_insights
from graph import nodes


class ConfidenceAndVisionTests(unittest.TestCase):
    def test_unavailable_vision_and_voice_do_not_inject_fake_070(self):
        speech = {"score": 0.20}
        nlp = {"score": 0.30}
        alignment = {"score": 0.20}
        vision = {"available": False, "score": 0.70, "reason": "no_vision_metrics"}
        voice = {"available": False, "confidence_score": 0.68, "reason": "no_audio"}

        score = compute_confidence(speech, nlp, alignment, vision, voice)
        expected = round((0.20 * 0.20 + 0.30 * 0.30 + 0.20 * 0.20) / 0.70, 3)
        self.assertEqual(score, expected)
        self.assertLess(score, 0.30)  # Fake 0.70 vision would have inflated this above 0.35

    def test_all_five_modalities_use_base_weights(self):
        score = compute_confidence(
            {"score": 1.0},
            {"score": 0.5},
            {"score": 1.0},
            {"available": True, "score": 0.5},
            {"available": True, "confidence_score": 1.0},
        )
        expected = round(0.20 * 1.0 + 0.30 * 0.5 + 0.20 * 1.0 + 0.15 * 0.5 + 0.15 * 1.0, 3)
        self.assertEqual(score, expected)

    def test_vision_node_uses_client_mediapipe_metrics_and_avoids_stub_score(self):
        real = nodes.vision_node({"vision_metrics": {"eye_contact_score": 0.9, "posture_score": 0.7}})
        self.assertTrue(real["vision"]["available"])
        self.assertEqual(real["vision"]["score"], 0.8)
        self.assertEqual(real["vision"]["source"], "client_mediapipe")

        missing = nodes.vision_node({})
        self.assertFalse(missing["vision"]["available"])
        self.assertIsNone(missing["vision"]["score"])

        raw_only = nodes.vision_node({"video_frames_b64": ["abc"]})
        self.assertFalse(raw_only["vision"]["available"])
        self.assertIsNone(raw_only["vision"]["score"])

    def test_degraded_modules_reported_explicitly(self):
        degraded = list_degraded_modules(
            speech={"score": 0.8},
            nlp={"score": 0.7, "error": "boom"},
            alignment={"score": 0.8},
            voice={"available": False, "reason": "no_audio"},
            vision={"available": False, "reason": "no_vision_metrics"},
            emotion={"available": False, "reason": "disabled"},
        )
        self.assertIn("nlp:error", degraded)
        self.assertIn("voice:no_audio", degraded)
        self.assertIn("vision:no_vision_metrics", degraded)
        self.assertIn("emotion:disabled", degraded)


class CriticAndMemoryTests(unittest.TestCase):
    def test_critic_catches_generic_fluff_and_fabricated_wpm(self):
        draft = {
            "strengths": ["Clear tone"],
            "weaknesses": [],
            "suggestions": ["Slow down from 185 WPM"],
            "coaching_note": "Great job overall! You spoke at 185 WPM which was rushed.",
        }
        res = critique_insights(
            draft,
            speech={"score": 0.50, "pace_available": False, "fillers": 4},
            nlp={"score": 0.80},
            alignment={"score": 0.80},
        )
        self.assertFalse(res["passed"])
        codes = " ".join(res["issues"])
        self.assertIn("generic_phrase", codes)
        self.assertIn("fabricated_wpm", codes)
        self.assertIn("missing_weaknesses", codes)

    def test_critic_passes_score_grounded_fallback_with_memory(self):
        speech = {"score": 0.45, "pace_available": False, "fillers": 7}
        nlp = {"score": 0.82}
        alignment = {"score": 0.84}
        prior = ["Frequent filler words reduced delivery impact."]

        insights = _rule_based_fallback("INTERVIEW", nlp, alignment, speech, 0.70, prior_weaknesses=prior)
        critic = critique_insights(insights, speech, nlp, alignment, prior_weaknesses=prior)
        self.assertTrue(critic["passed"], critic["issues"])

    def test_prompt_injects_prior_weaknesses_and_critic_feedback(self):
        prompt = _build_prompt(
            "INTERVIEW",
            {"score": 0.6, "fillers": 4, "wpm_estimate": None},
            {"clarity": 0.7, "structure": 0.7, "relevance": 0.7},
            {"matchedSignals": [], "missingSignals": ["metrics"]},
            {"available": False},
            {"dominant_emotion": "neutral"},
            0.65,
            "My answer",
            prior_weaknesses=["Missing metrics in answers"],
            critic_feedback="ungrounded_weakness: mention alignment",
        )
        self.assertIn("Recurring Weaknesses From Previous Sessions", prompt)
        self.assertIn("Missing metrics in answers", prompt)
        self.assertIn("Revision Required (Critic Feedback on Previous Draft)", prompt)
        self.assertIn("ungrounded_weakness", prompt)

    def test_insights_and_critic_nodes_track_attempts_and_feedback(self):
        bad_draft = {
            "strengths": ["Good"],
            "weaknesses": [],
            "suggestions": ["Try harder"],
            "coaching_note": "Great job, keep going!",
        }
        state = {
            "scenario": "INTERVIEW",
            "user_text": "My answer",
            "speech": {"score": 0.45, "fillers": 6, "pace_available": False},
            "nlp": {"score": 0.80},
            "alignment": {"score": 0.80},
            "voice": {"available": False},
            "emotion": {"available": False},
            "vision": {"available": False},
            "confidence": 0.65,
            "insight_attempts": 0,
        }
        with patch.object(nodes, "generate_insights", return_value=bad_draft):
            out = nodes.insights_node(state)
        self.assertEqual(out["insight_attempts"], 1)
        critic_out = nodes.insight_critic_node({**state, **out})
        self.assertFalse(critic_out["insight_critic"]["passed"])
        self.assertIsNotNone(critic_out["critic_feedback"])


if __name__ == "__main__":
    unittest.main()
