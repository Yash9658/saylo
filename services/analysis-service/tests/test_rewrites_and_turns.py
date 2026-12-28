"""Unit tests for turn-by-turn STAR coverage, speech issue highlighting, and grounded rewrites."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules import rewrite
from graph import nodes


class RewriteAndTurnScoreTests(unittest.TestCase):
    def test_find_speech_issues_identifies_fillers_and_hedges(self):
        out = rewrite.find_speech_issues("Um like I basically sort of fixed the thing, you know, maybe.")
        self.assertGreaterEqual(out["fillers"], 4)
        self.assertGreaterEqual(out["hedges"], 3)
        self.assertIn("um", out["filler_words"])
        self.assertIn("basically", out["filler_words"])
        self.assertIn("sort of", out["hedge_words"])

    def test_detect_star_coverage_flags_present_and_missing_elements(self):
        strong = (
            "When checkout latency spiked during peak traffic, my goal was to stabilize p95 response times. "
            "I profiled SQL queries and added Redis caching, which reduced latency by 62%."
        )
        cov = rewrite.detect_star_coverage(strong)
        self.assertTrue(cov["situation"])
        self.assertTrue(cov["task"])
        self.assertTrue(cov["action"])
        self.assertTrue(cov["result"])

        weak = "We worked on some backend updates and stuff."
        wcov = rewrite.detect_star_coverage(weak)
        self.assertFalse(wcov["result"])

    def test_has_ungrounded_numbers_blocks_fabricated_metrics(self):
        original = "I improved caching in our API service and made queries faster."
        fabricated = "I implemented Redis caching in our API service, cutting latency by 45% across 10000 users."
        faithful = "I implemented caching in our API service to make queries faster. [Add your measured metric here.]"
        self.assertTrue(rewrite.has_ungrounded_numbers(original, fabricated))
        self.assertFalse(rewrite.has_ungrounded_numbers(original, faithful))

    def test_rewrite_turn_rejects_llm_fabrication_and_falls_back(self):
        turn = {
            "turn_index": 1,
            "question": "Tell me about a project.",
            "answer": "Um like I basically worked on our API caching and stuff to make it faster.",
            "score": 0.55,
            "fillers": 3,
            "star_coverage": {"situation": False, "task": False, "action": False, "result": False},
        }
        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"}), \
             patch.object(rewrite, "_call_gemini_rewrite", return_value="I cut API latency by 73% saving 50000 dollars."):
            res = rewrite.rewrite_turn("INTERVIEW", turn)
        self.assertTrue(res["guard_rejected_fabrication"])
        self.assertEqual(res["generated_by"], "deterministic_cleanup")
        self.assertNotIn("73%", res["improved"])
        self.assertGreater(res["fillers_removed"], 0)

    def test_rewrite_weak_answers_prioritizes_lowest_scoring_turns(self):
        turns = [
            {"turn_index": 1, "question": "Q1", "answer": "When latency spiked, my goal was clear; I profiled SQL and reduced errors by 40%.", "score": 0.92, "fillers": 0, "star_coverage": {"situation": True, "task": True, "action": True, "result": True}},
            {"turn_index": 2, "question": "Q2", "answer": "Um like we kind of updated the deployment script maybe.", "score": 0.45, "fillers": 2, "star_coverage": {"situation": False, "task": False, "action": False, "result": False}},
            {"turn_index": 3, "question": "Q3", "answer": "I fixed a bug in login flow and things worked okay after that.", "score": 0.62, "fillers": 0, "star_coverage": {"situation": False, "task": False, "action": True, "result": False}},
        ]
        results = rewrite.rewrite_weak_answers("INTERVIEW", turns, max_rewrites=2)
        self.assertEqual([r["turn_index"] for r in results], [2, 3])

    def test_nlp_node_emits_turn_scores_without_changing_legacy_keys(self):
        transcript = [
            {"speaker": "ai", "text": "Why this role?"},
            {"speaker": "user", "text": "Um I like want to build scalable backend APIs."},
            {"speaker": "ai", "text": "Give an example."},
            {"speaker": "user", "text": "When traffic spiked, I added Redis caching and reduced latency by 50%."},
        ]
        with patch.object(nodes, "analyze_language", side_effect=[
            {"score": 0.5, "clarity": 0.5, "structure": 0.5, "relevance": 0.5, "scoring_method": "fixture"},
            {"score": 0.9, "clarity": 0.9, "structure": 0.9, "relevance": 0.9, "scoring_method": "fixture"},
        ]):
            out = nodes.nlp_node({"scenario": "INTERVIEW", "transcript": transcript, "user_text": "fallback"})
        nlp_out = out["nlp"]
        self.assertEqual(nlp_out["score"], 0.7)
        self.assertEqual(nlp_out["answer_count"], 2)
        self.assertEqual(len(nlp_out["turn_scores"]), 2)
        self.assertGreaterEqual(nlp_out["turn_scores"][0]["fillers"], 2)
        self.assertTrue(nlp_out["turn_scores"][1]["star_coverage"]["result"])


if __name__ == "__main__":
    unittest.main()
