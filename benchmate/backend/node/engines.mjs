// One task of the pages' engines for the server (js_engines.py; the Telegram bot): a JSON request on stdin,
// {ok, result} or {ok: false, error} on stdout. Pure computation: no network, no files besides the imports.
import { normalizeShot } from '../../web/shot-parser.js';
import { diagnoseShot } from '../../web/diagnostic-engine.js';
import { technicalScore } from '../../web/tech-scores.js';
import { explainContext, contextKey } from '../../web/shot-explain.js';
import { assessMachineHealth } from '../../web/machine-health-engine.js';

const MAX_FINDINGS = 12;

// as the Viewer: the taste is the shot's note, its tasting notes the descriptors
function diagnosis(shotJson, profile) {
  const shot = normalizeShot(shotJson);
  return { shot, d: diagnoseShot(shot, profile || null, { descriptors: shot.notes?.notes || '' }, []) };
}

function summary(d) {
  return {
    score: d.tooShort ? null : (d.technicalScore ?? null), too_short: !!d.tooShort, confidence: d.confidence || null,
    action: d.recommendation?.action || null, detail: d.recommendation?.detail || null,
    findings: (d.findings || []).slice(0, MAX_FINDINGS).map(f => ({ severity: f.severity, title: f.title })),
  };
}

const TASKS = {
  diagnose: ({ shot, profile }) => summary(diagnosis(shot, profile).d),
  score: ({ shot, profile }) => ({ score: technicalScore(shot, profile || null) }),
  explain: ({ shot, profile, bean }) => {
    const { shot: s, d } = diagnosis(shot, profile);
    const context = explainContext(s, d, { profile: profile || null, bean: bean || null });
    return { context, key: contextKey(context), diagnosis: summary(d) };
  },
  health: ({ live, shots, profiles }) => assessMachineHealth({ live, shots: (shots || []).map(normalizeShot), profiles: profiles || [] }),
};

let input = '';
process.stdin.setEncoding('utf8');
for await (const chunk of process.stdin) input += chunk;
try {
  const req = JSON.parse(input);
  const fn = TASKS[req.task];
  if (!fn) throw new Error(`unknown task ${req.task}`);
  process.stdout.write(JSON.stringify({ ok: true, result: fn(req) }));
} catch (e) {
  process.stdout.write(JSON.stringify({ ok: false, error: String(e?.message || e) }));
}
