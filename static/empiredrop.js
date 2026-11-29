/* Two accessible tabs, one live feed. Never fetch EmpireDrop from the browser.
   The existing app.js refreshes /public-state every 60 seconds. */
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const shuffle = byId('shuffleTab');
  const empire = byId('empireTab');
  if (!shuffle || !empire) return;
  const tabs = [shuffle, empire];
  function select(which, focus = false) {
    for (const tab of tabs) {
      const active = tab === which;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      tab.classList.toggle('active', active);
      byId(tab.getAttribute('aria-controls')).hidden = !active;
    }
    // The existing Shuffle freshness label belongs to Shuffle alone.
    const status = document.querySelector('#leaderboard > .section-title .source-status');
    if (status) status.hidden = which === empire;
    if (focus) which.focus();
  }
  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => select(tab));
    tab.addEventListener('keydown', event => {
      if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
      event.preventDefault();
      const index = event.key === 'Home' ? 0 : event.key === 'End' ? 1 :
        (i + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
      select(tabs[index], true);
    });
  });

  // This handler is idempotent and updates only EmpireDrop's own elements.
  function render(board) {
    if (!board || !Array.isArray(board.rows)) return;
    const rows = new Map(board.rows.map(row => [Number(row.rank), row]));
    for (let rank = 1; rank <= 15; rank++) {
      const row = rows.get(rank);
      const name = rank < 4 ? document.querySelector(`[data-empire-name="${rank}"]`) :
        document.querySelector(`[data-empire-row-name="${rank}"]`);
      const wager = rank < 4 ? document.querySelector(`[data-empire-wager="${rank}"]`) :
        document.querySelector(`[data-empire-row-wager="${rank}"]`);
      if (name) name.textContent = row?.username ?? 'Open position';
      if (wager) wager.textContent = row?.wager ?? '—';
    }
    byId('empireMessage').textContent = board.label || 'Waiting for EmpireDrop';
    byId('empireChecked').textContent = board.updated_at ?
      'Last confirmed: ' + new Intl.DateTimeFormat('en-US', {
        timeZone: 'America/New_York', dateStyle: 'medium', timeStyle: 'short'
      }).format(new Date(board.updated_at * 1000)) + ' ET' : 'No confirmed update yet';
  }
  document.addEventListener('empiredrop:update', e => render(e.detail));
  try {
    const bootstrap = JSON.parse(document.body.dataset.bootstrap || '{}');
    render(bootstrap.empiredrop);
  } catch { /* Keep the static unavailable state if bootstrap fails. */ }
  select(shuffle);
})();
