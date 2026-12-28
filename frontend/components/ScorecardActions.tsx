"use client";

import { useState } from "react";
import { Download, Copy, Check } from "lucide-react";
import { buildScorecardMarkdown, safeScorecardFilename, type ScorecardSession } from "@/lib/scorecard";

const SPEECH_HIGHLIGHT_RE = /(\b(?:um+|uh+|like|you know|basically|actually|sort of|kind of|i guess|maybe|thing|stuff|whatever|probably)\b)/gi;
const SPEECH_HIGHLIGHT_EXACT_RE = /^(?:um+|uh+|like|you know|basically|actually|sort of|kind of|i guess|maybe|thing|stuff|whatever|probably)$/i;

export function HighlightedTranscript({ text }: { text: string }) {
  const parts = (text || "").split(SPEECH_HIGHLIGHT_RE);
  return (
    <>
      {parts.map((part, idx) =>
        SPEECH_HIGHLIGHT_EXACT_RE.test(part) ? (
          <mark
            key={idx}
            style={{
              background: "rgba(217, 119, 6, 0.22)",
              color: "var(--ink)",
              padding: "0.05rem 0.3rem",
              borderRadius: "4px",
              fontWeight: 600,
            }}
          >
            {part}
          </mark>
        ) : (
          <span key={idx}>{part}</span>
        )
      )}
    </>
  );
}

export function ScorecardExportButtons({
  session,
  isDemo = false,
}: {
  session: ScorecardSession;
  isDemo?: boolean;
}) {
  const [copied, setCopied] = useState(false);

  function handleDownload() {
    const markdown = buildScorecardMarkdown(session, { isDemo });
    const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = safeScorecardFilename(session);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  async function handleCopy() {
    const markdown = buildScorecardMarkdown(session, { isDemo });
    try {
      await navigator.clipboard.writeText(markdown);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
      <button type="button" className="btn btn-ghost" onClick={handleDownload}>
        <Download size={14} />
        <span>Download Scorecard (.md)</span>
      </button>
      <button type="button" className="btn btn-ghost" onClick={() => void handleCopy()}>
        {copied ? <Check size={14} style={{ color: "var(--emerald)" }} /> : <Copy size={14} />}
        <span>{copied ? "Copied!" : "Copy Markdown"}</span>
      </button>
    </div>
  );
}

export function GapAnalysisCard({ gap }: { gap: ScorecardSession["gapAnalysis"] }) {
  if (!gap || (!(gap.matchedSkills ?? []).length && !(gap.missingSkills ?? []).length)) {
    return null;
  }
  return (
    <div className="card" style={{ borderLeft: "4px solid var(--accent)" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem", marginBottom: "0.75rem" }}>
        <h3>Resume ↔ JD Gap Analysis</h3>
        {gap.matchRatio != null && (
          <span className="badge badge-indigo">
            {Math.round(gap.matchRatio * 100)}% Skill Overlap
          </span>
        )}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 240px), 1fr))", gap: "0.875rem" }}>
        <div>
          <div style={{ fontSize: "0.75rem", fontWeight: 700, textTransform: "uppercase", color: "var(--emerald)", marginBottom: "0.4rem" }}>
            Matched Skills
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
            {(gap.matchedSkills ?? []).length > 0 ? (
              gap.matchedSkills?.map((skill) => (
                <span key={skill} className="badge badge-emerald" style={{ fontSize: "0.75rem" }}>
                  {skill}
                </span>
              ))
            ) : (
              <span style={{ fontSize: "0.8125rem", color: "var(--text-3)" }}>None detected</span>
            )}
          </div>
        </div>
        <div>
          <div style={{ fontSize: "0.75rem", fontWeight: 700, textTransform: "uppercase", color: "var(--amber)", marginBottom: "0.4rem" }}>
            JD Gaps Probed
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
            {(gap.missingSkills ?? []).length > 0 ? (
              gap.missingSkills?.map((skill) => (
                <span key={skill} className="badge badge-amber" style={{ fontSize: "0.75rem" }}>
                  {skill}
                </span>
              ))
            ) : (
              <span style={{ fontSize: "0.8125rem", color: "var(--emerald)" }}>Full overlap detected</span>
            )}
          </div>
        </div>
      </div>
      {(gap.probeQuestions ?? []).length > 0 && (
        <div style={{ marginTop: "0.875rem", paddingTop: "0.75rem", borderTop: "1px solid var(--border)" }}>
          <div style={{ fontSize: "0.75rem", fontWeight: 700, textTransform: "uppercase", color: "var(--text-3)", marginBottom: "0.4rem" }}>
            Targeted Follow-up Probes
          </div>
          <ul style={{ margin: 0, paddingLeft: "1.2rem", display: "flex", flexDirection: "column", gap: "0.3rem", fontSize: "0.85rem", color: "var(--ink)" }}>
            {gap.probeQuestions?.map((q, idx) => <li key={idx}>{q}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
