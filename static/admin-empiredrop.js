/* Private EmpireDrop status only. No Shuffle request or credential handling.
 * Polling replaces only this panel. On session expiry it removes private names.
 */
(() => {
  'use strict';
  const root = document.getElementById('empireAdminTitle');
  if (!root) return;
  const status = document.getElementById('empireAdminStatus');
  const tbody = document.getElementById('empireAdminRows');
  const check = document.getElementById('empireAdminLastCheck');
  if (!status || !tbody || !check) return;
  let pending = false;
  const fmt = unix => unix ? new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', dateStyle: 'medium', timeStyle: 'short',
  }).format(new Date(unix * 1000)) + ' ET' : 'No verified update';

  function clearPrivate(message) {
    tbody.replaceChildren();
    status.textContent = message;
  }
  function draw(data) {
    // textContent and createElement prevent provider names being interpreted as HTML.
    const items = document.createDocumentFragment();
    (Array.isArray(data.rows) ? data.rows.slice(0, 15) : []).forEach(row => {
      const tr = document.createElement('tr');
      for (const value of [String(row.rank).padStart(2, '0'), row.username, row.wager]) {
        const td = document.createElement('td');
        td.textContent = String(value ?? '');
        tr.appendChild(td);
      }
      items.appendChild(tr);
    });
    if (!items.childNodes.length) {
      const tr = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = 3;
      td.textContent = 'No confirmed EmpireDrop results in this race window.';
      tr.appendChild(td);
      items.appendChild(tr);
    }
    tbody.replaceChildren(items);
    status.textContent = data.label || 'Waiting for EmpireDrop';
    check.textContent = 'Confirmed: ' + fmt(data.updated_at) + ' · Last attempt: ' + fmt(data.attempt_at);
  }
  async function poll() {
    if (pending || document.hidden) return;
    pending = true;
    try {
      const controller = new AbortController();
      // Prefer a simple fixed short-lived request; no app secret is in the browser.
      const response = await fetch('/admin/empiredrop/status', {
        credentials: 'same-origin', cache: 'no-store', headers: {'Accept': 'application/json'}, signal: controller.signal,
      });
      if (response.status === 401 || response.status === 403) {
        clearPrivate('Admin session expired. Sign in again to see private rankings.');
        return;
      }
      if (!response.ok) throw new Error('The EmpireDrop status request failed.');
      draw(await response.json());
    } catch {
      status.textContent = 'Connection interrupted. Previously displayed results may be outdated.';
    } finally {
      pending = false;
    }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  window.setInterval(poll, 60000);
})();
