/* Placement arrows live for exactly 45 seconds after confirmed placement changes.
 * Only opaque, per-race identity hashes reach the browser; masked names are not identifiers.
 */
(() => {
  'use strict';
  const holdMs = 45000;
  const previous = {shuffle:null, empire:null};
  const seenAt = {shuffle:new Map(), empire:new Map()};
  function element(provider, rank) {
    return provider === 'shuffle'
      ? document.querySelector(`[data-rank="${rank}"] [data-name]`)
      : document.querySelector(rank <= 3 ? `[data-empire-name="${rank}"]` : `[data-empire-row-name="${rank}"]`);
  }
  function mark(provider, name, rank, changed) {
    if (!name) return;
    const parent = name.parentElement;
    if (!parent) return;
    let arrow = parent.querySelector(`[data-motion="${provider}"]`);
    if (!arrow) {
      arrow = document.createElement('span');
      arrow.dataset.motion = provider;
      arrow.className = 'rank-move';
      arrow.hidden = true;
      name.after(arrow);
    }
    if (changed) {
      arrow.className = 'rank-move ' + (changed.direction === 'up' ? 'up' : 'down');
      arrow.textContent = (changed.direction === 'up' ? '▲ ' : '▼ ') + changed.steps;
      arrow.setAttribute('aria-label', `${changed.direction} ${changed.steps} place${changed.steps === 1 ? '' : 's'}`);
      seenAt[provider].set(rank, {at:Date.now(), direction:changed.direction, steps:changed.steps});
    }
    const movement = seenAt[provider].get(rank);
    if (!movement || Date.now()-movement.at>=holdMs) {
      arrow.hidden = true;
      if (movement) seenAt[provider].delete(rank);
    } else {
      arrow.hidden = false;
    }
  }
  function update(provider, rows) {
    if (!Array.isArray(rows)) return;
    const current = new Map(rows.filter(row => typeof row.id === 'string' && row.id.length)
      .map(row => [row.id, Number(row.rank)]));
    const old = previous[provider];
    for (const row of rows) {
      const rank = Number(row.rank);
      const before = old?.get(row.id);
      const delta = Number.isInteger(before) ? before-rank : 0;
      mark(provider, element(provider, rank), rank,
        delta ? {direction:delta>0?'up':'down',steps:Math.abs(delta)} : null);
    }
    // Clear expired indicators for empty positions, too.
    for (let rank=1;rank<=15;rank++) {
      if (rows.some(row => Number(row.rank)===rank)) continue;
      mark(provider,element(provider,rank),rank,null);
    }
    previous[provider] = current;
  }
  document.addEventListener('shuffle:update',event=>update('shuffle',event.detail?.rows));
  document.addEventListener('empiredrop:update',event=>update('empire',event.detail?.rows));
  try {
    const boot = JSON.parse(document.body.dataset.bootstrap || '{}');
    if (Array.isArray(boot.rows)) update('shuffle',boot.rows);
    if (Array.isArray(boot.empiredrop?.rows)) update('empire',boot.empiredrop.rows);
  } catch { /* The server still renders the current standings without JavaScript. */ }
  window.setInterval(() => {
    if (document.hidden) return;
    for (const provider of ['shuffle','empire']) {
      for (let rank=1;rank<=15;rank++) mark(provider,element(provider,rank),rank,null);
    }
  },1000);
})();
