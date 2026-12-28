export type GapAnalysis = {
  jdSkills?: string[];
  resumeSkills?: string[];
  matchedSkills?: string[];
  missingSkills?: string[];
  matchRatio?: number | null;
  probeQuestions?: string[];
};

export type ScorecardSession = {
  id?: string;
  title?: string | null;
  scenario?: string;
  status?: string;
  createdAt?: string;
  gapAnalysis?: GapAnalysis | null;
  segments?: Array<{
    id?: string;
    speaker: string;
    text: string;
  }>;
  analysis?: {
    confidence?: number | null;
    speechMetrics?: { score?: number | null } | null;
    nlpMetrics?: { score?: number | null } | null;
    alignment?: { score?: number | null; notes?: string[] } | null;
    strengths?: string[];
    weaknesses?: string[];
    suggestions?: string[];
    insights?: {
      critic?: { passed?: boolean } | null;
      attempts?: number;
      degraded_modules?: string[];
      turn_scores?: Array<{
        turn_index?: number;
        question?: string;
        answer?: string;
        score?: number;
        fillers?: number;
        star_coverage?: {
          situation?: boolean;
          task?: boolean;
          action?: boolean;
          result?: boolean;
        };
      }>;
      rewrites?: Array<{
        turn_index?: number;
        original_score?: number;
        original?: string;
        improved?: string;
        fillers_removed?: number;
        hedges_removed?: number;
        star_missing?: string[];
        generated_by?: string;
      }>;
    } | null;
  } | null;
};

function fmtPct(value?: number | null): string {
  return value != null && Number.isFinite(value) ? `${Math.round(value * 100)}%` : "N/A";
}

function slugify(value: string): string {
  const slug = value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
  return slug || "session";
}

export function safeScorecardFilename(session: ScorecardSession): string {
  const label = slugify(session.title || session.scenario || "session");
  const suffix = slugify(session.id || "report").slice(0, 12);
  return `saylo-scorecard-${label}-${suffix}.md`;
}

export function buildScorecardMarkdown(
  session: ScorecardSession,
  options: { isDemo?: boolean } = {}
): string {
  const lines: string[] = [];
  const title = session.title || "Practice Session";
  lines.push(`# ${title} — Saylo Coaching Scorecard`);
  lines.push("");

  if (options.isDemo) {
    lines.push("> **Note:** Synthetic sample preview data (generated locally for demo inspection).");
    lines.push("");
  }

  lines.push(`- **Scenario:** ${session.scenario || "INTERVIEW"}`);
  lines.push(`- **Status:** ${session.status || "READY"}`);
  if (session.createdAt) {
    lines.push(`- **Date:** ${session.createdAt}`);
  }
  lines.push("");

  const analysis = session.analysis;
  if (analysis) {
    lines.push("## Performance Breakdown");
    lines.push("");
    lines.push("| Dimension | Score |");
    lines.push("| :--- | ---: |");
    lines.push(`| Overall Confidence | ${fmtPct(analysis.confidence)} |`);
    lines.push(`| Speech | ${fmtPct(analysis.speechMetrics?.score)} |`);
    lines.push(`| Language | ${fmtPct(analysis.nlpMetrics?.score)} |`);
    lines.push(`| Alignment | ${fmtPct(analysis.alignment?.score)} |`);
    lines.push("");

    const critic = analysis.insights?.critic;
    const degraded = analysis.insights?.degraded_modules ?? [];
    if (critic || degraded.length > 0) {
      if (critic) {
        const passes = analysis.insights?.attempts ?? 1;
        lines.push(
          `- **Coaching Check:** ${critic.passed ? "Grounded & Verified" : "Returned after max retries"} (${passes} pass${passes > 1 ? "es" : ""})`
        );
      }
      if (degraded.length > 0) {
        lines.push(`- **Excluded Modalities:** ${degraded.map((m) => m.split(":")[0]).join(", ")}`);
      }
      lines.push("");
    }

    if ((analysis.strengths ?? []).length > 0) {
      lines.push("## Key Strengths");
      lines.push("");
      for (const s of analysis.strengths ?? []) lines.push(`- ${s}`);
      lines.push("");
    }

    if ((analysis.weaknesses ?? []).length > 0) {
      lines.push("## Focus Areas");
      lines.push("");
      for (const w of analysis.weaknesses ?? []) lines.push(`- ${w}`);
      lines.push("");
    }

    const suggestions = [...(analysis.suggestions ?? []), ...(analysis.alignment?.notes ?? [])];
    if (suggestions.length > 0) {
      lines.push("## Coaching Suggestions");
      lines.push("");
      suggestions.forEach((s, idx) => lines.push(`${idx + 1}. ${s}`));
      lines.push("");
    }

    const turns = analysis.insights?.turn_scores ?? [];
    if (turns.length > 0) {
      lines.push("## Turn-by-Turn STAR Scorecard");
      lines.push("");
      turns.forEach((turn, idx) => {
        const star = turn.star_coverage ?? {};
        const badge = [
          star.situation ? "S" : "s",
          star.task ? "T" : "t",
          star.action ? "A" : "a",
          star.result ? "R" : "r",
        ].join("/");
        lines.push(
          `### Turn ${turn.turn_index ?? idx + 1} (${fmtPct(turn.score)} · ${turn.fillers ?? 0} filler(s) · STAR: \`${badge}\`)`
        );
        if (turn.question) lines.push(`- **Question:** ${turn.question}`);
        if (turn.answer) lines.push(`- **Answer:** ${turn.answer}`);
        lines.push("");
      });
    }

    const rewrites = analysis.insights?.rewrites ?? [];
    if (rewrites.length > 0) {
      lines.push("## Before vs. After Answer Rewrites");
      lines.push("");
      for (const rw of rewrites) {
        const mode = rw.generated_by === "gemini" ? "AI rewrite (fact-guarded)" : "Clean-up rewrite";
        lines.push(`### Turn ${rw.turn_index ?? "?"} (Original ${fmtPct(rw.original_score)} · ${mode})`);
        if (rw.original) lines.push(`- **Original:** ${rw.original}`);
        if (rw.improved) lines.push(`- **Sharper Rewrite:** ${rw.improved}`);
        if ((rw.star_missing ?? []).length > 0) {
          lines.push(`- **Missing STAR elements:** ${rw.star_missing?.join(", ")}`);
        }
        lines.push("");
      }
    }
  }

  const gap = session.gapAnalysis;
  if (gap && ((gap.matchedSkills ?? []).length > 0 || (gap.missingSkills ?? []).length > 0)) {
    lines.push("## Resume ↔ JD Gap Analysis");
    lines.push("");
    if (gap.matchRatio != null) {
      lines.push(`- **Skill Overlap:** ${fmtPct(gap.matchRatio)}`);
    }
    if ((gap.matchedSkills ?? []).length > 0) {
      lines.push(`- **Matched Skills:** ${gap.matchedSkills?.join(", ")}`);
    }
    if ((gap.missingSkills ?? []).length > 0) {
      lines.push(`- **Missing / Gap Skills:** ${gap.missingSkills?.join(", ")}`);
    }
    if ((gap.probeQuestions ?? []).length > 0) {
      lines.push("- **Targeted Probe Questions:**");
      for (const q of gap.probeQuestions ?? []) lines.push(`  - ${q}`);
    }
    lines.push("");
  }

  const segments = session.segments ?? [];
  if (segments.length > 0) {
    lines.push("## Full Transcript");
    lines.push("");
    for (const seg of segments) {
      const speaker = seg.speaker === "ai" ? "Coach" : "You";
      lines.push(`**${speaker}:** ${seg.text}`);
      lines.push("");
    }
  }

  return lines.join("\n").trimEnd() + "\n";
}
