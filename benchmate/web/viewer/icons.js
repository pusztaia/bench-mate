// @ts-check
// The Shot Viewer's small pictograms (symbols of icons/ui.svg, drawn with the text colour): why a shot stopped, and the chart's curves. Every one is a
// stroke drawing in `currentColor`, so both themes work; the words live in aria-label / title, never only in the picture.
import { icon } from '../util.js';

const NAMES = ['scale', 'clock', 'gauge', 'drop', 'thermometer', 'faucet', 'funnel', 'target', 'tag', 'octagon'];
const SIZE = size => (size <= 17 ? 'gm-icon-s' : size >= 22 ? 'gm-icon-l' : '');

/** A pictogram of icons/ui.svg; 'stop' and an unknown name are the stopped-by-hand drawing (the sprite's plain 'stop' is the Stop button's). */
export const pictogram = (name, size = 20) => icon(NAMES.includes(name) ? name : 'stop-circle', SIZE(size));

/** The pictogram of each chart curve (by its SERIES key) and of the two chart switches. */
export const SERIES_ICON = {
  pressure: 'gauge', pressure_target: 'target', flow: 'faucet', flow_target: 'target', weight: 'scale',
  temperature: 'thermometer', temperature_target: 'target', puck_flow: 'funnel', scale_flow: 'scale', water: 'drop',
  '@names': 'tag', '@stops': 'octagon',
};

const STOP = {
  target_volumetric: ['scale', 'weight stop'],
  duration: ['clock', 'time limit'],
  aborted: ['stop', 'stopped by hand'],
};

/** The pictogram name for a stop reason's key (scale, clock or stop). */
export const stopPictogram = key => STOP[String(key ?? '')]?.[0] ?? 'stop';

/** The pictogram that says why a shot ended, as an element with its words in aria-label and title; '' when nothing was recorded. */
export function stopReason(name) {
  const key = String(name ?? '');
  if (!key || key === 'none') return '';
  const [picture, words] = STOP[key] ?? ['stop', key.replace(/_/g, ' ')];
  const text = `Stopped by: ${words}`;
  return `<span class="stop-ico" role="img" aria-label="${text.replace(/[&<>"']/g, '')}" title="${text.replace(/[&<>"']/g, '')}">${pictogram(picture, 24)}</span>`;
}
