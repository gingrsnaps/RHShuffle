/* Only server-rendered, masked results are returned by this public feed. */
(() => {
  'use strict';
  let busy = false;
  const message = document.getElementById('empireHistoryNetwork');
  const url = new URL('/history-state?provider=empiredrop', location.origin);
  const race = new URL(location.href).searchParams.get('race');
  if (race) url.searchParams.set('race', race);

  async function refresh() {
    const panel = document.getElementById('empireHistoryResults');
    if (!panel || busy || document.hidden) return;
    busy = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
      url.searchParams.set('panel_version', panel.dataset.version);
      const response = await fetch(url, {cache: 'no-store', signal: controller.signal});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (data.release !== document.body.dataset.release) {
        message.textContent = 'A new version is available. Reload to update the page.';
        message.hidden = false;
        return;
      }
      message.hidden = true;
      if (data.panel == null || panel.contains(document.activeElement)) return;
      const picker = document.getElementById('empireRaceSelect');
      const selected = picker?.querySelector('option[selected]') || picker?.options[0];
      if (selected && picker.value !== selected.value) return;
      const documentNext = new DOMParser().parseFromString(data.panel, 'text/html');
      const updated = documentNext.getElementById('empireHistoryResults');
      if (!updated) throw Error();
      panel.replaceWith(updated);
    } catch {
      message.textContent = 'History update delayed. Saved results are still visible.';
      message.hidden = false;
    } finally {
      clearTimeout(timer);
      busy = false;
    }
  }
  setInterval(refresh, 90000);
  document.addEventListener('visibilitychange', refresh);
})();
