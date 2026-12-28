const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');

function loadTs(path) {
  const exports = {};
  const source = ts.transpileModule(fs.readFileSync(path, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }
  }).outputText;
  vm.runInNewContext(source, { exports, Number, Math });
  return exports;
}

const { buildScorecardMarkdown, safeScorecardFilename } = loadTs('frontend/lib/scorecard.ts');

test('buildScorecardMarkdown formats scores, STAR turns, rewrites, gap analysis, and demo banner', () => {
  const md = buildScorecardMarkdown(
    {
      id: 'demo-001',
      title: 'Backend Engineer Mock',
      scenario: 'INTERVIEW',
      status: 'READY',
      createdAt: '2026-12-29T00:00:00Z',
      gapAnalysis: {
        matchRatio: 0.67,
        matchedSkills: ['Python', 'FastAPI'],
        missingSkills: ['Kubernetes'],
        probeQuestions: ['Share any experience with Kubernetes.']
      },
      analysis: {
        confidence: 0.78,
        speechMetrics: { score: 0.74 },
        nlpMetrics: { score: 0.81 },
        alignment: { score: 0.79, notes: ['Quantify latency impact.'] },
        strengths: ['Clear ownership of API design'],
        weaknesses: ['Cut filler words'],
        suggestions: ['Pause before answering'],
        insights: {
          critic: { passed: true },
          attempts: 1,
          degraded_modules: ['vision:unavailable'],
          turn_scores: [
            {
              turn_index: 1,
              question: 'Tell me about a caching bug.',
              answer: 'Um we fixed a Redis issue.',
              score: 0.62,
              fillers: 1,
              star_coverage: { situation: true, task: false, action: true, result: false }
            }
          ],
          rewrites: [
            {
              turn_index: 1,
              original_score: 0.62,
              original: 'Um we fixed a Redis issue.',
              improved: 'We resolved a Redis caching regression.',
              star_missing: ['task', 'result'],
              generated_by: 'deterministic'
            }
          ]
        }
      },
      segments: [
        { speaker: 'ai', text: 'Tell me about a caching bug.' },
        { speaker: 'user', text: 'Um we fixed a Redis issue.' }
      ]
    },
    { isDemo: true }
  );

  assert.match(md, /Synthetic sample preview data/);
  assert.match(md, /\| Overall Confidence \| 78% \|/);
  assert.match(md, /Grounded & Verified/);
  assert.match(md, /Excluded Modalities:\*\* vision/);
  assert.match(md, /STAR: `S\/t\/A\/r`/);
  assert.match(md, /We resolved a Redis caching regression\./);
  assert.match(md, /Matched Skills:\*\* Python, FastAPI/);
  assert.match(md, /Missing \/ Gap Skills:\*\* Kubernetes/);
  assert.match(md, /\*\*Coach:\*\* Tell me about a caching bug\./);
});

test('safeScorecardFilename produces a safe markdown filename', () => {
  const filename = safeScorecardFilename({ id: 'abc/123456789012', title: 'SDE Interview: Round 1!' });
  assert.equal(filename, 'saylo-scorecard-sde-interview-round-1-abc-12345678.md');
});
