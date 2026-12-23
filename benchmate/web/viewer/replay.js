// @ts-check
// The replay clock of the Shot Viewer: a cursor that runs through a shot. The caller passes the current time (performance.now() or a test
// value) to every call; nothing here sets a timer, so it is stepped the same way in the page and in the tests.

/** createReplay({ duration (s), speed }) -> { state: { playing, t, speed }, play(now), stop(), tick(now) -> t, seek(t) -> t, setSpeed(speed, now) } */
export function createReplay({ duration = 0, speed = 1 } = {}) {
  const length = Number.isFinite(duration) && duration > 0 ? duration : 0;
  const state = { playing: false, t: 0, speed: speed > 0 ? speed : 1 };
  let last = 0;

  const clamp = t => Math.min(length, Math.max(0, Number.isFinite(t) ? t : 0));
  const advance = now => {
    if (state.playing) {
      state.t = clamp(state.t + (now - last) / 1000 * state.speed);
      last = now;
      if (state.t >= length) state.playing = false;
    }
    return state.t;
  };

  return {
    state,
    // start (or restart from the beginning when the cursor is at the end); nothing to play in an empty shot
    play(now) {
      if (!length) return;
      if (state.t >= length) state.t = 0;
      state.playing = true;
      last = now;
    },
    stop() { state.playing = false; },
    tick: advance,
    seek(t) { state.t = clamp(t); return state.t; },
    setSpeed(next, now) {
      advance(now);
      state.speed = next > 0 ? next : state.speed;
    },
  };
}
