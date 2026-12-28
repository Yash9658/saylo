"""Unit tests for deterministic Resume ↔ JD gap analysis and context integration."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.context import build_structured_context, format_context_for_prompt
from services.gap_analyzer import analyze_resume_jd_gap, extract_canonical_skills


class GapAnalyzerTests(unittest.TestCase):
    def test_extract_canonical_skills_normalizes_and_respects_boundaries(self):
        text = "Built APIs with Postgres, K8s, React.js, CI/CD, and C++. My reaction time redistributed load."
        skills = extract_canonical_skills(text)
        self.assertIn("PostgreSQL", skills)
        self.assertIn("Kubernetes", skills)
        self.assertIn("React", skills)
        self.assertIn("CI/CD", skills)
        self.assertIn("C++", skills)
        self.assertNotIn("Redis", skills)
        self.assertNotIn("JavaScript", skills)
        self.assertNotIn("SQL", skills)

    def test_gap_analysis_computes_overlap_missing_and_probes(self):
        resume = "Backend engineer experienced with Python, FastAPI, PostgreSQL, Docker, and Pytest."
        jd = (
            "Role: Backend Engineer\n"
            "We run microservices on Python, FastAPI, PostgreSQL, Redis, Kubernetes, and Prometheus.\n"
            "Required: Event Sourcing, OpenAPI"
        )
        gap = analyze_resume_jd_gap(resume, jd)
        self.assertIsNotNone(gap)
        self.assertIn("Python", gap["matchedSkills"])
        self.assertIn("FastAPI", gap["matchedSkills"])
        self.assertIn("PostgreSQL", gap["matchedSkills"])
        self.assertIn("Redis", gap["missingSkills"])
        self.assertIn("Kubernetes", gap["missingSkills"])
        self.assertIn("Observability", gap["missingSkills"])
        self.assertIn("Event Sourcing", gap["missingSkills"])
        self.assertGreater(gap["matchRatio"], 0.0)
        self.assertLess(gap["matchRatio"], 1.0)
        self.assertGreaterEqual(len(gap["probeQuestions"]), 1)
        self.assertLessEqual(len(gap["probeQuestions"]), 3)

    def test_empty_or_missing_jd_returns_none(self):
        self.assertIsNone(analyze_resume_jd_gap("Python developer", ""))
        self.assertIsNone(analyze_resume_jd_gap("", None))
        self.assertIsNone(analyze_resume_jd_gap("Python", "Friendly teammate who loves coffee"))

    def test_context_and_prompt_include_gap_analysis(self):
        _raw, ctx = build_structured_context({
            "scenario": "INTERVIEW",
            "resumeText": "Built FastAPI services with PostgreSQL and Docker.",
            "jobDescription": "Role: Software Engineer\nCompany: Acme\nStack: FastAPI, PostgreSQL, Redis, Kubernetes",
        })
        self.assertIsNotNone(ctx["gapAnalysis"])
        self.assertEqual(ctx["gapAnalysis"]["matchRatio"], 0.5)
        prompt = format_context_for_prompt(ctx)
        self.assertIn("Resume-JD skill overlap: 50%", prompt)
        self.assertIn("JD skill gaps to probe fairly", prompt)
        self.assertIn("Redis", prompt)
        self.assertIn("Kubernetes", prompt)


if __name__ == "__main__":
    unittest.main()
