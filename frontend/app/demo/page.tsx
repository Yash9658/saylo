"use client";

import { useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Sparkles,
} from "lucide-react";
import {
  GapAnalysisCard,
  HighlightedTranscript,
  ScorecardExportButtons,
} from "@/components/ScorecardActions";
import type { ScorecardSession } from "@/lib/scorecard";

// Clearly labeled synthetic preview session so visitors can inspect the full
// coaching report, STAR scorecard, fact-guarded rewrites, and gap analyzer
// without creating an account or invoking external APIs.
const DEMO_SESSION: ScorecardSession = {
  id: "sample-backend-01",
  title: "Backend Software Engineer — Sample Mock Interview",
  scenario: "INTERVIEW",
  status: "READY",
  createdAt: "2026-12-28T10:30:00Z",
  gapAnalysis: {
    matchRatio: 0.71,
    jdSkills: ["Python", "FastAPI", "PostgreSQL", "Redis", "Docker", "Kubernetes", "Observability"],
    resumeSkills: ["Python", "FastAPI", "PostgreSQL", "Redis", "Docker", "Testing"],
    matchedSkills: ["Python", "FastAPI", "PostgreSQL", "Redis", "Docker"],
    missingSkills: ["Kubernetes", "Observability"],
    probeQuestions: [
      "The role lists Kubernetes as relevant—can you share any direct experience with Kubernetes or how you would ramp up on it quickly?",
      "The role lists Observability as relevant—can you share any direct experience with Observability or how you would ramp up on it quickly?",
    ],
  },
  analysis: {
    confidence: 0.79,
    speechMetrics: { score: 0.74 },
    nlpMetrics: { score: 0.83 },
    alignment: {
      score: 0.8,
      notes: [
        "Tie each technical decision back to a measurable outcome you directly observed.",
        "Address missing job-description skills (Kubernetes, Observability) with a concrete ramp-up plan rather than skipping them.",
      ],
    },
    strengths: [
      "Strong ownership language when describing Redis caching and PostgreSQL connection safety.",
      "Clear logical progression from diagnosing latency bottlenecks to validating the fix.",
      "Directly addressed follow-up trade-offs without overclaiming unverified metrics.",
    ],
    weaknesses: [
      "Filler words (um, basically, kind of) cluster in the opening 10 seconds of Turn 1 and Turn 3.",
      "Turn 1 omitted the explicit task constraint and quantifiable result until prompted.",
    ],
    suggestions: [
      "Take one silent beat before starting behavioral answers instead of leading with 'um' or 'basically'.",
      "Close every technical story with the exact before/after metric or operational guardrail you verified.",
      "Prepare one 45-second learning example showing how you would approach Kubernetes rollouts and Prometheus alerts.",
    ],
    insights: {
      critic: { passed: true },
      attempts: 2,
      degraded_modules: ["vision:camera_off_excluded_from_weight"],
      turn_scores: [
        {
          turn_index: 1,
          question: "Walk me through a performance issue you diagnosed in an API service.",
          answer:
            "Um, basically our listings endpoint was kind of slow under load, so I checked the database queries and added Redis caching. Like, after that it was way faster and handled traffic better.",
          score: 0.62,
          fillers: 4,
          star_coverage: { situation: true, task: false, action: true, result: false },
        },
        {
          turn_index: 2,
          question: "How did you verify the cache would not serve stale writes or crash if Redis went down?",
          answer:
            "I invalidated cached prefixes on writes using Redis SCAN, configured a fail-open fallback to PostgreSQL when Redis disconnected, and tested both paths with automated integration tests returning zero 5xx errors.",
          score: 0.91,
          fillers: 0,
          star_coverage: { situation: true, task: true, action: true, result: true },
        },
        {
          turn_index: 3,
          question: "This role uses Kubernetes and Prometheus alerts. How have you handled production observability?",
          answer:
            "I guess I haven't actually managed Kubernetes in production yet, I mostly used Docker Compose and structured health checks. Maybe I would learn Helm charts and alert rules in the first couple weeks.",
          score: 0.68,
          fillers: 3,
          star_coverage: { situation: true, task: false, action: true, result: false },
        },
      ],
      rewrites: [
        {
          turn_index: 1,
          original_score: 0.62,
          original:
            "Um, basically our listings endpoint was kind of slow under load, so I checked the database queries and added Redis caching. Like, after that it was way faster and handled traffic better.",
          improved:
            "Our listings endpoint slowed down under concurrent load. I profiled the database queries and introduced Redis caching, which reduced repeated database reads and kept the endpoint responsive under load.",
          fillers_removed: 4,
          hedges_removed: 1,
          star_missing: ["task", "result"],
          generated_by: "gemini",
        },
        {
          turn_index: 3,
          original_score: 0.68,
          original:
            "I guess I haven't actually managed Kubernetes in production yet, I mostly used Docker Compose and structured health checks. Maybe I would learn Helm charts and alert rules in the first couple weeks.",
          improved:
            "I have not managed Kubernetes in production yet; my deployment work has focused on Docker Compose and structured health checks. To ramp up quickly, I would map those container health patterns onto Helm charts and Prometheus alert rules in my first two weeks.",
          fillers_removed: 3,
          hedges_removed: 2,
          star_missing: ["task", "result"],
          generated_by: "gemini",
        },
      ],
    },
  },
  segments: [
    { speaker: "ai", text: "Walk me through a performance issue you diagnosed in an API service." },
    {
      speaker: "user",
      text: "Um, basically our listings endpoint was kind of slow under load, so I checked the database queries and added Redis caching. Like, after that it was way faster and handled traffic better.",
    },
    { speaker: "ai", text: "How did you verify the cache would not serve stale writes or crash if Redis went down?" },
    {
      speaker: "user",
      text: "I invalidated cached prefixes on writes using Redis SCAN, configured a fail-open fallback to PostgreSQL when Redis disconnected, and tested both paths with automated integration tests returning zero 5xx errors.",
    },
    { speaker: "ai", text: "This role uses Kubernetes and Prometheus alerts. How have you handled production observability?" },
    {
      speaker: "user",
      text: "I guess I haven't actually managed Kubernetes in production yet, I mostly used Docker Compose and structured health checks. Maybe I would learn Helm charts and alert rules in the first couple weeks.",
    },
  ],
};

function RadialScore({ value, label, size = 110 }: { value: number; label: string; size?: number }) {
  const r = size * 0.38;
  const circ = 2 * Math.PI * r;
  const fill = circ * (1 - value);
  const strokeWidth = size * 0.08;

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: "0.5rem" }}>
      <div style={{ position: "relative", width: size, height: size }}>
        <svg role="img" aria-label={`${label}: ${Math.round(value * 100)}%`} width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#dce8ec" strokeWidth={strokeWidth} />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="var(--accent)"
            strokeWidth={strokeWidth}
            strokeDasharray={circ}
            strokeDashoffset={fill}
            strokeLinecap="round"
            transform={`rotate(-90 ${size / 2} ${size / 2})`}
          />
        </svg>
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: `${size * 0.22}px`,
            fontWeight: 800,
            color: "#154f67",
          }}
        >
          {Math.round(value * 100)}%
        </div>
      </div>
      <span style={{ fontSize: "0.8125rem", fontWeight: 700, color: "var(--text-2)" }}>{label}</span>
    </div>
  );
}

export default function DemoReportPage() {
  const [onlyNeedsPolish, setOnlyNeedsPolish] = useState(false);
  const analysis = DEMO_SESSION.analysis!;
  const allTurns = analysis.insights?.turn_scores ?? [];
  const visibleTurns = onlyNeedsPolish ? allTurns.filter((t) => (t.score ?? 0) < 0.75) : allTurns;

  return (
    <div className="animate-fade-in" style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
      {/* Transparent Sample Banner */}
      <div
        className="card"
        role="note"
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "0.75rem",
          padding: "0.85rem 1.25rem",
          borderLeft: "4px solid var(--accent)",
          background: "rgba(41, 110, 145, 0.06)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", fontSize: "0.85rem", color: "var(--ink)" }}>
          <Sparkles size={15} style={{ color: "var(--accent)", flexShrink: 0 }} />
          <span>
            <strong>Sample Demo Report</strong> — synthetic preview data with no sign-in required. Rewrites demonstrate fact-guarded editing (no invented metrics).
          </span>
        </div>
        <Link href="/session" className="btn btn-primary" style={{ padding: "0.4rem 0.9rem", fontSize: "0.8125rem" }}>
          <span>Try Live Session</span>
          <ArrowRight size={13} />
        </Link>
      </div>

      {/* Header */}
      <div className="card-glow" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1.25rem" }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.4rem" }}>
            <span className="badge badge-indigo">Interview</span>
            <span className="badge badge-emerald">SAMPLE PREVIEW</span>
          </div>
          <h1>{DEMO_SESSION.title}</h1>
          <p style={{ color: "var(--text-2)", marginTop: "0.25rem", fontSize: "0.875rem" }}>
            Inspect every output of the LangGraph coaching pipeline: STAR coverage, critic check, gap analysis, and Markdown export.
          </p>
          <div style={{ marginTop: "0.9rem" }}>
            <ScorecardExportButtons session={DEMO_SESSION} isDemo />
          </div>
        </div>
        <RadialScore value={analysis.confidence ?? 0} label="Overall Confidence" size={110} />
      </div>

      {/* Performance Breakdown */}
      <div className="card">
        <h2 style={{ marginBottom: "1rem" }}>Performance Breakdown</h2>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 140px), 1fr))", gap: "1rem" }}>
          {[
            ["Speech", analysis.speechMetrics?.score, "var(--accent)"],
            ["Language", analysis.nlpMetrics?.score, "var(--accent)"],
            ["Alignment", analysis.alignment?.score, "var(--emerald)"],
            ["Overall", analysis.confidence, "#735200"],
          ].map(([label, val, color]) => (
            <div key={String(label)} style={{ textAlign: "center", padding: "0.75rem", background: "rgba(255,255,255,0.7)", borderRadius: "var(--radius-md)", border: "1px solid var(--border)" }}>
              <div style={{ fontSize: "1.625rem", fontWeight: 800, color: String(color) }}>
                {val != null ? `${Math.round(Number(val) * 100)}%` : "—"}
              </div>
              <div style={{ fontSize: "0.75rem", fontWeight: 700, color: "var(--text-3)", textTransform: "uppercase", marginTop: "0.2rem" }}>{label}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Critic & Modality Transparency */}
      <div className="card" style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem", alignItems: "center", justifyContent: "space-between", padding: "0.875rem 1.25rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.8125rem", color: "var(--ink)" }}>
          <CheckCircle2 size={14} style={{ color: "var(--emerald)" }} />
          <span>
            <strong>Coaching Check:</strong> Grounded & Verified · 2 passes (retry refined specificity)
          </span>
        </div>
        <div style={{ fontSize: "0.75rem", color: "var(--text-3)" }}>
          Excluded from score: vision (camera off — dynamic weight re-normalization, no fake default)
        </div>
      </div>

      {/* Resume ↔ JD Gap Analysis */}
      <GapAnalysisCard gap={DEMO_SESSION.gapAnalysis} />

      {/* Strengths & Focus Areas */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 300px), 1fr))", gap: "1.25rem" }}>
        <div className="card" style={{ borderLeft: "4px solid var(--emerald)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", marginBottom: "0.75rem" }}>
            <CheckCircle2 size={16} style={{ color: "var(--emerald)" }} />
            <h3>Key Strengths</h3>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
            {(analysis.strengths ?? []).map((s, i) => (
              <div key={i} style={{ fontSize: "0.875rem", color: "var(--ink)", display: "flex", gap: "0.5rem" }}>
                <span style={{ color: "var(--emerald)", fontWeight: 800 }}>•</span>
                <span>{s}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card" style={{ borderLeft: "4px solid var(--amber)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", marginBottom: "0.75rem" }}>
            <AlertTriangle size={16} style={{ color: "var(--amber)" }} />
            <h3>Focus Areas</h3>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
            {(analysis.weaknesses ?? []).map((w, i) => (
              <div key={i} style={{ fontSize: "0.875rem", color: "var(--ink)", display: "flex", gap: "0.5rem" }}>
                <span style={{ color: "var(--amber)", fontWeight: 800 }}>•</span>
                <span>{w}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Turn-by-Turn STAR Scorecard */}
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.875rem" }}>
          <h3>Turn-by-Turn Scorecard</h3>
          <div style={{ display: "flex", gap: "0.4rem" }}>
            <button
              type="button"
              className={`btn ${!onlyNeedsPolish ? "btn-primary" : "btn-ghost"}`}
              style={{ padding: "0.3rem 0.7rem", fontSize: "0.75rem" }}
              onClick={() => setOnlyNeedsPolish(false)}
            >
              All Turns ({allTurns.length})
            </button>
            <button
              type="button"
              className={`btn ${onlyNeedsPolish ? "btn-primary" : "btn-ghost"}`}
              style={{ padding: "0.3rem 0.7rem", fontSize: "0.75rem" }}
              onClick={() => setOnlyNeedsPolish(true)}
            >
              Needs Polish ({allTurns.filter((t) => (t.score ?? 0) < 0.75).length})
            </button>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          {visibleTurns.map((turn, idx) => {
            const star = turn.star_coverage ?? {};
            const starItems = [
              ["S", Boolean(star.situation), "Situation"],
              ["T", Boolean(star.task), "Task"],
              ["A", Boolean(star.action), "Action"],
              ["R", Boolean(star.result), "Result"],
            ] as const;
            return (
              <div
                key={idx}
                style={{
                  padding: "0.875rem 1rem",
                  borderRadius: "var(--radius-md)",
                  border: "1px solid var(--border)",
                  background: "rgba(255,255,255,0.65)",
                }}
              >
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", justifyContent: "space-between", alignItems: "center", marginBottom: "0.4rem" }}>
                  <strong style={{ fontSize: "0.875rem" }}>Turn {turn.turn_index ?? idx + 1}</strong>
                  <div style={{ display: "flex", gap: "0.35rem", alignItems: "center", flexWrap: "wrap" }}>
                    {starItems.map(([letter, hit, title]) => (
                      <span
                        key={letter}
                        title={`${title}: ${hit ? "covered" : "missing"}`}
                        style={{
                          fontSize: "0.7rem",
                          fontWeight: 700,
                          padding: "0.15rem 0.45rem",
                          borderRadius: "999px",
                          background: hit ? "rgba(16, 185, 129, 0.16)" : "rgba(148, 163, 184, 0.18)",
                          color: hit ? "var(--emerald)" : "var(--text-3)",
                        }}
                      >
                        {letter}
                      </span>
                    ))}
                    <span style={{ fontSize: "0.75rem", color: "var(--text-3)", marginLeft: "0.25rem" }}>
                      {Math.round(Number(turn.score ?? 0) * 100)}% · {turn.fillers ?? 0} filler{turn.fillers === 1 ? "" : "s"}
                    </span>
                  </div>
                </div>
                {turn.question && (
                  <div style={{ fontSize: "0.78rem", color: "var(--text-3)", marginBottom: "0.3rem" }}>
                    Q: {turn.question}
                  </div>
                )}
                <div style={{ fontSize: "0.85rem", color: "var(--ink)", lineHeight: 1.5 }}>
                  <HighlightedTranscript text={turn.answer ?? ""} />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Before vs. After Rewrites */}
      <div className="card" style={{ borderLeft: "4px solid var(--accent)" }}>
        <h3 style={{ marginBottom: "0.875rem" }}>Before vs. After Answer Rewrites</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          {(analysis.insights?.rewrites ?? []).map((rw, idx) => (
            <div key={idx} style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", justifyContent: "space-between", fontSize: "0.8rem", color: "var(--text-3)" }}>
                <span><strong>Turn {rw.turn_index}</strong> · Original {Math.round(Number(rw.original_score ?? 0) * 100)}%</span>
                <span>
                  {rw.fillers_removed ? `${rw.fillers_removed} filler(s) cut · ` : ""}
                  {rw.hedges_removed ? `${rw.hedges_removed} hedge(s) cut · ` : ""}
                  {(rw.star_missing ?? []).length > 0 ? `Missing: ${rw.star_missing?.join(", ")} · ` : ""}
                  Fact-guarded rewrite
                </span>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 260px), 1fr))", gap: "0.75rem" }}>
                <div style={{ padding: "0.75rem 0.9rem", borderRadius: "var(--radius-md)", border: "1px solid var(--border)", background: "rgba(255,255,255,0.55)", fontSize: "0.84rem", lineHeight: 1.5 }}>
                  <div style={{ fontSize: "0.7rem", fontWeight: 700, textTransform: "uppercase", color: "var(--amber)", marginBottom: "0.25rem" }}>Original</div>
                  <HighlightedTranscript text={rw.original ?? ""} />
                </div>
                <div style={{ padding: "0.75rem 0.9rem", borderRadius: "var(--radius-md)", border: "1px solid rgba(16, 185, 129, 0.35)", background: "rgba(16, 185, 129, 0.06)", fontSize: "0.84rem", lineHeight: 1.5 }}>
                  <div style={{ fontSize: "0.7rem", fontWeight: 700, textTransform: "uppercase", color: "var(--emerald)", marginBottom: "0.25rem" }}>Sharper Rewrite</div>
                  {rw.improved}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Footer Nav */}
      <div className="action-row" style={{ display: "flex", justifyContent: "center", gap: "0.875rem", marginTop: "0.5rem" }}>
        <Link href="/" className="btn btn-ghost">
          <ArrowLeft size={14} />
          <span>Back Home</span>
        </Link>
        <Link href="/session" className="btn btn-primary">
          <span>Start Your Own Live Session</span>
          <ArrowRight size={14} />
        </Link>
      </div>
    </div>
  );
}
