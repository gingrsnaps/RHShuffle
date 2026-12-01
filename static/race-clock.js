/* Shared, server-aligned countdown presentation. No requests or animation loop. */
(() => {
  'use strict';
  const nodes = new WeakMap();
  const setText = (element, value) => {
    if (element && element.textContent !== String(value)) element.textContent = String(value);
  };
  function calculate(period, now) {
    const start = Number(period?.start_time), end = Number(period?.end_time);
    const valid = Number.isFinite(start) && Number.isFinite(end) && Number.isFinite(now) && start > 0 && end > start;
    const phase = !valid ? 'unconfigured' : now < start ? 'upcoming' : now >= end ? 'ended' : 'active';
    const remaining = valid ? Math.max(0, Math.ceil((phase === 'upcoming' ? start : end) - now)) : 0;
    const parts = {
      days: String(Math.floor(remaining / 86400)).padStart(2, '0'),
      hours: String(Math.floor(remaining / 3600) % 24).padStart(2, '0'),
      minutes: String(Math.floor(remaining / 60) % 60).padStart(2, '0'),
      seconds: String(remaining % 60).padStart(2, '0'),
    };
    const text = phase === 'unconfigured' ? 'Race dates unavailable' : phase === 'ended' ? 'Race complete' :
      parts.days + 'd ' + parts.hours + 'h ' + parts.minutes + 'm ' + parts.seconds + 's';
    const label = phase === 'upcoming' ? 'RACE STARTS IN' : phase === 'active' ? 'RACE ENDS IN' : 'RACE SCHEDULE';
    return {phase, remaining, parts, text, label};
  }
  function render(element, period, now) {
    const view = calculate(period, now);
    if (!element) return view;
    let fields = nodes.get(element);
    if (!fields) {
      fields = {grid: element.querySelector('[data-clock-grid]'), state: element.querySelector('[data-clock-state]'),
        parts: Object.fromEntries(Object.keys(view.parts).map(key => [key, element.querySelector('[data-clock-part="' + key + '"]')]))};
      nodes.set(element, fields);
    }
    const running = view.phase === 'active' || view.phase === 'upcoming';
    if (fields.grid) fields.grid.hidden = !running;
    if (fields.state) fields.state.hidden = running;
    for (const key of Object.keys(view.parts)) setText(fields.parts[key], view.parts[key]);
    setText(fields.state, view.text);
    const accessible = running ? (view.phase === 'upcoming' ? 'Race starts in ' : 'Race ends in ') +
      Number(view.parts.days) + ' days, ' + Number(view.parts.hours) + ' hours, ' + Number(view.parts.minutes) +
      ' minutes, ' + Number(view.parts.seconds) + ' seconds' : view.text;
    if (element.getAttribute('aria-label') !== accessible) element.setAttribute('aria-label', accessible);
    return view;
  }
  globalThis.RedRaceClock = Object.freeze({calculate, render});
})();
