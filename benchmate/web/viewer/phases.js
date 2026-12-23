// @ts-check
// The Shot Viewer's per-phase figures. phaseTable(shot, { view, aggregation }) turns a normalised shot (shot-parser.js) into the rows of the
// phase table: the Standard view (time, water, weight, pressure, flow, puck flow, temperature) or the System info view (the machine's
// flags), with pressure and the flows shown as start/end, average or min/max. Pure: no DOM, no network (tests/run-viewer.mjs).

export const VIEWS = [{ key: 'standard', label: 'Standard' }, { key: 'system', label: 'System Info' }];
export const AGGREGATIONS = [
  { key: 'startEnd', label: 'Start/End', suffix: 'S/E' },
  { key: 'average', label: 'Avg', suffix: 'Avg' },
  { key: 'minMax', label: 'Min/Max', suffix: 'Range' },
];
export const TABLE_HINT = 'Swipe the table sideways for more columns →';

const finite = v => typeof v === 'number' && Number.isFinite(v);
const one = v => finite(v) ? v.toFixed(1) : '–';
const cell = (text, note = '') => ({ text, note });

// why a phase ended, in words
const REASONS = { duration: 'time limit', target_volumetric: 'weight stop' };
export const reasonText = name => !name || name === 'none' ? '' : (REASONS[name] ?? String(name).replace(/_/g, ' '));

/** The slices of the sample list that make up the phases: [{ from, to (exclusive), name, startS, reason }]. */
function segments(shot) {
  const samples = shot.samples;
  const marks = (shot.phase_transitions ?? []).filter(m => finite(m.sample_index) && m.sample_index < samples.length)
    .sort((a, b) => a.sample_index - b.sample_index);
  if (!marks.length) return [{ from: 0, to: samples.length, name: samples[0]?.phase_name && samples[0].phase_name !== 'Unknown' ? samples[0].phase_name : 'Shot', startS: samples[0]?.time_s, reason: shot.raw?.shot?.final_exit_reason_name ?? '' }];
  return marks.map((m, i) => ({
    from: m.sample_index, to: marks[i + 1]?.sample_index ?? samples.length,
    name: m.phase_name || `Phase ${m.phase_number ?? i + 1}`,
    startS: finite(m.time_s) ? m.time_s : samples[m.sample_index]?.time_s,
    reason: marks[i + 1] ? marks[i + 1].transition_reason_name : (shot.raw?.shot?.final_exit_reason_name ?? ''),
  }));
}

const pick = (list, get) => list.map(get).filter(finite);
const mean = values => values.length ? values.reduce((a, b) => a + b, 0) / values.length : NaN;

/** One reading summarised as the aggregation asks: first/last, the mean, or the lowest/highest. */
function summary(list, get, aggregation, digits = 1) {
  const v = pick(list, get);
  if (!v.length) return '–';
  if (aggregation === 'average') return mean(v).toFixed(digits);
  if (aggregation === 'minMax') return `${Math.min(...v).toFixed(digits)}/${Math.max(...v).toFixed(digits)}`;
  return `${v[0].toFixed(digits)}/${v[v.length - 1].toFixed(digits)}`;
}

/** Water pumped over a stretch: the flow of each sample over the time until the next sample (the last sample of the shot has no next). */
function waterOf(samples, from, to) {
  let ml = 0;
  for (let i = from; i < to && i < samples.length - 1; i++) {
    const flow = samples[i].pump_flow_ml_s, dt = samples[i + 1].time_s - samples[i].time_s;
    if (finite(flow) && dt > 0) ml += flow * dt;
  }
  return ml;
}

/** How much a reading rose over a stretch, measured from the end of the stretch before (the first stretch from its own first sample). */
function riseOf(samples, from, to, get) {
  const end = pick(samples.slice(Math.max(from, to - 1), to), get)[0];
  const base = pick(samples.slice(Math.max(0, from - 1), Math.max(1, from) ), get)[0];
  return finite(end) && finite(base) ? end - base : NaN;
}

const FLAGS = [
  ['shot_started_volumetric', 'Start Volumetric'], ['currently_volumetric', 'Currently Volumetric'], ['bluetooth_scale_connected', 'BT Scale Connected'],
  ['active_scale_connected', 'Scale Connected'], ['volumetric_available', 'Volumetric Avail.'], ['extended_recording', 'Extended Record'],
];
const mark = v => v === true ? '✓' : v === false ? '✗' : '–';

function standardTable(shot, aggregation) {
  const samples = shot.samples, suffix = AGGREGATIONS.find(a => a.key === aggregation).suffix;
  const columns = [{ key: 'number', label: '#' }, { key: 'phase', label: 'Phase' }, { key: 'time', label: 'Time' }, { key: 'water', label: 'Water' }, { key: 'weight', label: 'Weight (g)' },
    { key: 'pressure', label: `Pressure (bar) ${suffix}` }, { key: 'flow', label: `Flow (ml/s) ${suffix}` }, { key: 'puck', label: `Puck Flow (ml/s) ${suffix}` }, { key: 'temp', label: '°C Avg' }];
  const figures = (list, from, to) => [
    summary(list, s => s.pressure_bar, aggregation), summary(list, s => s.pump_flow_ml_s, aggregation), summary(list, s => s.puck_flow_ml_s, aggregation),
  ].map(t => cell(t)).concat([cell(finite(mean(pick(list, s => s.temperature_c))) ? mean(pick(list, s => s.temperature_c)).toFixed(1) + '°' : '–')]);
  const segs = segments(shot);
  const lastTime = samples[samples.length - 1].time_s;
  const rows = segs.map((seg, i) => {
    const list = samples.slice(seg.from, seg.to);
    const endS = segs[i + 1]?.startS ?? lastTime;
    const rise = riseOf(samples, seg.from, seg.to, s => s.scale_weight_g);
    const calc = riseOf(samples, seg.from, seg.to, s => s.estimated_weight_g);
    return {
      number: i + 1, name: seg.name, badge: reasonText(seg.reason), tag: i === segs.length - 1 && seg.reason === 'target_volumetric' ? 'Brew by Weight' : '',
      cells: [cell(`${one(endS - seg.startS)} s`), cell(`${one(waterOf(samples, seg.from, seg.to))} ml`), cell(`${one(rise)} g`, finite(calc) ? `Calc: ${one(calc)} g` : ''), ...figures(list, seg.from, seg.to)],
    };
  });
  const finalWeight = finite(shot.shot?.final_weight_g) ? shot.shot.final_weight_g : samples[samples.length - 1].scale_weight_g;
  const total = {
    number: '', name: 'Total', badge: '', tag: '',
    cells: [cell(`${one(finite(shot.shot?.duration_s) ? shot.shot.duration_s : lastTime - samples[0].time_s)} s`), cell(`${one(waterOf(samples, 0, samples.length))} ml`), cell(`${one(finalWeight)} g`), ...figures(samples, 0, samples.length)],
  };
  return { columns, rows, total };
}

function systemTable(shot) {
  const samples = shot.samples;
  const columns = [{ key: 'number', label: '#' }, { key: 'phase', label: 'Phase' }, { key: 'samples', label: 'Samples' }, ...FLAGS.map(([key, label]) => ({ key, label }))];
  const flagCells = (from, to, noted) => FLAGS.map(([key]) => {
    const first = samples[from]?.system_info?.[key];
    let note = '';
    if (noted) for (let i = from + 1; i < to; i++) {
      const v = samples[i].system_info?.[key];
      if (typeof v === 'boolean' && v !== first) { note = `Sample ${i - from + 1} (${samples[i].sample_index}) → ${v}`; break; }
    }
    return cell(mark(first), note);
  });
  const rows = segments(shot).map((seg, i) => ({ number: i + 1, name: seg.name, badge: '', tag: '', cells: [cell(String(seg.to - seg.from)), ...flagCells(seg.from, seg.to, true)] }));
  const total = { number: '', name: 'Total', badge: '', tag: '', cells: [cell(String(samples.length)), ...flagCells(0, samples.length, false)] };
  return { columns, rows, total };
}

/** { columns: [{key,label}], rows: [{number,name,badge,tag,cells:[{text,note}]}], total, hint }; no rows for a shot with fewer than two samples. */
export function phaseTable(shot, { view = 'standard', aggregation = 'startEnd' } = {}) {
  const samples = (shot?.samples ?? []).filter(s => finite(s.time_s));
  if (samples.length < 2) {
    return { columns: view === 'system' ? systemTable({ samples: [{ time_s: 0, system_info: {} }, { time_s: 0, system_info: {} }], phase_transitions: [] }).columns : standardTable({ samples: [{ time_s: 0 }, { time_s: 0 }], phase_transitions: [] }, aggregation).columns, rows: [], total: null, hint: TABLE_HINT };
  }
  const clean = { ...shot, samples };
  const table = view === 'system' ? systemTable(clean) : standardTable(clean, aggregation);
  return { ...table, hint: TABLE_HINT };
}
