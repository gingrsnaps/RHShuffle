/* A race link and its calendar are one draft. Only a verified preview can publish. */
(() => {
  'use strict';
  const id = name => document.getElementById(name);
  if (!id('empireAdminTitle')) return;
  const text = (name, value) => { const node = id(name); if (node) node.textContent = String(value ?? ''); };
  const show = (name, value) => { const node = id(name); if (node) node.hidden = !value; };
  const form = id('empireDraftForm');
  const mode = id('empireMode'), start = id('empireStart'), end = id('empireEnd'), link = id('empireRaceLink');
  const pool = id('empirePrizePool');
  const rewards = [...document.querySelectorAll('[data-empire-reward]')];
  const token = form?.elements.namedItem('settings_token');
  const csrf = form?.elements.namedItem('csrf')?.value || id('empireKeysForm')?.elements.namedItem('csrf')?.value;
  let pending = false, busy = false, expired = false, validation = null, preview = null;
  let published = {}, generation = 0, historySignature = '';
  const fmt = time => time ? new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', dateStyle: 'medium', timeStyle: 'short'
  }).format(new Date(time * 1000)) + ' ET' : 'No confirmed update yet';
  const windowText = value => [value?.start_et || value?.start_input || '', value?.end_et || value?.end_input || ''].join(' → ');
  const draft = () => ({race_link: link?.value.trim() || '', mode: mode?.value || 'custom',
    start_et: start?.value || '', end_et: end?.value || '', settings_token: token?.value || '',
    prize_pool_usd: pool?.value.trim() || '',
    prize_rewards_usd: Object.fromEntries(rewards.map(field => [field.dataset.empireReward, field.value.trim()]))});
  const signature = () => JSON.stringify(draft());
  function sourceSlug(value) {
    const raw = String(value || '').trim();
    if (!raw.includes('://')) return raw;
    try {
      const url = new URL(raw);
      if (url.origin === 'https://empiredrop.com' && !url.username && !url.password && url.pathname.startsWith('/c/red/')) return url.pathname.slice(7).replace(/\/$/, '');
    } catch { /* Invalid drafts are still kept and validated by the server. */ }
    return raw;
  }
  const scopeSignature = () => JSON.stringify([sourceSlug(link?.value), mode?.value, start?.value, end?.value]);
  let poolScope = scopeSignature();
  const isCurrentPreset = () => sourceSlug(link?.value) === '2000-code-red-leaderboard-7582tql1zt' &&
    mode?.value === 'custom' && start?.value === '2026-11-30T15:00' && end?.value === '2026-12-30T19:00';
  const announcedPool = value => value?.announced === true && value.currency === 'USD';
  const poolLabel = value => announcedPool(value) ? value.formatted : 'Not announced';
  function cents(value) {
    const raw = String(value || '').trim();
    if (!raw) return null;
    if (!/^\d+(?:\.\d{1,2})?$/.test(raw)) return NaN;
    const [whole, fraction = ''] = raw.split('.');
    const amount = Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
    return Number.isSafeInteger(amount) ? amount : NaN;
  }
  const usd = value => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(value / 100);
  function updateRewardTotals() {
    const values = rewards.map(field => cents(field.value));
    const filled = values.filter(value => value !== null), invalid = filled.some(value => !Number.isFinite(value));
    const total = invalid ? NaN : filled.reduce((sum, value) => sum + value, 0);
    const announced = cents(pool?.value);
    text('empireAllocatedTotal', Number.isFinite(total) ? usd(total) : 'Review amounts');
    text('empireRemainingTotal', announced !== null && Number.isFinite(announced) && Number.isFinite(total) ? usd(announced-total) : '—');
    const message = !filled.length ? 'No placement rewards configured. The announced pool can be published on its own.'
      : invalid ? 'Use non-negative USD amounts with no more than two decimal places.'
      : filled.length !== 10 ? 'Enter all ten amounts, including 0 for unpaid places.'
      : announced === null || !Number.isFinite(announced) ? 'Enter a prize pool or use the rewards total as the pool.'
      : announced !== total ? 'The ten rewards must total the announced prize pool before publication.'
      : 'All ten placement rewards match the announced prize pool.';
    text('empireRewardsValidation', message);
    text('empireRewardsSummary', !filled.length ? 'Not configured · USD' : filled.length === 10 && !invalid ? '10 amounts entered · USD' : `${filled.length} of 10 amounts entered`);
    if (id('empireUseRewardsTotal')) id('empireUseRewardsTotal').disabled = busy || expired || filled.length !== 10 || invalid;
  }
  function clearScopedPrizes() {
    if (pool) pool.value = '';
    rewards.forEach(field => { field.value = ''; });
  }
  const feedback = (message, kind = '') => {
    const node = id('empireDraftFeedback');
    if (node) { node.textContent = message; node.className = 'notice ' + kind; node.hidden = !message; }
  };
  const failure = error => error.name === 'AbortError'
    ? 'No confirmation received. Your draft is kept. Check the published race before retrying.'
    : String(error.message || 'Request failed.').slice(0, 500);
  function officialURL(value) {
    try { const url = new URL(value); return url.protocol === 'https:' && url.hostname === 'empiredrop.com' ? url.href : ''; }
    catch { return ''; }
  }
  function updateSchedulePreview() {
    if (!mode) return;
    const custom = mode.value === 'custom';
    start.required = end.required = custom;
    show('empireCustomDates', custom);
    text('empireSchedulePreview', custom
      ? `${(start.value || 'Choose a start').replace('T', ' ')} Eastern → ${(end.value || 'Choose an end').replace('T', ' ')} Eastern.`
      : 'Recurring monthly: the 28th at 6 PM Eastern to the next 28th at 6 PM Eastern. The provider must use those same dates.');
  }
  function invalidate(message = 'Draft changed · validate again') {
    validation = null;
    if (id('empirePublish')) id('empirePublish').disabled = true;
    text('empireDraftStatus', message);
    if (preview) text('empirePreviewBadge', 'Draft changed · revalidate');
  }
  function changed(event) {
    const scope = scopeSignature();
    if (scope !== poolScope) {
      const hadPrizes = !!pool?.value.trim() || rewards.some(field => field.value.trim());
      clearScopedPrizes();
      if (hadPrizes) { text('empirePrizeScopeNotice', 'Pool and rewards cleared because the race or dates changed.'); show('empirePrizeScopeNotice', true); }
      poolScope = scope;
    }
    if (event?.target === pool || rewards.includes(event?.target)) show('empirePrizeScopeNotice', false);
    invalidate(); feedback(''); updateSchedulePreview(); updateRewardTotals();
  }
  for (const field of [link, mode, start, end, pool, ...rewards]) {
    field?.addEventListener('input', changed);
    field?.addEventListener('change', changed);
  }
  function notifyDraftChange({keepPrizes = false} = {}) {
    if (keepPrizes) { poolScope = scopeSignature(); show('empirePrizeScopeNotice', false); }
    form?.dispatchEvent(new Event('input', {bubbles: true}));
    changed();
  }
  function freeze() {
    busy = true;
    const controls = form ? [...form.querySelectorAll('input:not([type="hidden"]),textarea,select,button')] : [];
    const states = controls.map(node => node.disabled);
    controls.forEach(node => { node.disabled = true; });
    form?.setAttribute('aria-busy', 'true');
    return () => {
      controls.forEach((node, index) => { node.disabled = expired || states[index]; });
      busy = false;
      form?.removeAttribute('aria-busy');
      if (id('empirePublish')) id('empirePublish').disabled = expired || !validation || validation.signature !== signature();
      updateRewardTotals();
    };
  }
  function clearPrivateStatus() {
    expired = true; validation = preview = null; published = {};
    id('empireAdminRows')?.replaceChildren(); id('empireHistoryList')?.replaceChildren();
    id('empirePreviewRows')?.replaceChildren();
    historySignature = '';
    id('empireHistoryLookup')?.querySelectorAll('input,button').forEach(node => { node.disabled = true; });
    if (id('empireHistorySearch')) { id('empireHistorySearch').value = ''; id('empireHistorySearch').disabled = true; }
    text('empireHistoryCount', ''); text('empireHistoryMatches', 'Sign in to view history.');
    show('empireHistoryFeedback', false);
    id('empirePublished')?.removeAttribute('data-state');
    if (id('empirePlayerSearch')) { id('empirePlayerSearch').value = ''; id('empirePlayerSearch').disabled = true; }
    text('empirePlayerSearchStatus', 'Sign in to view players.'); show('empirePlayerSearchEmpty', false);
    id('empireRacePicker')?.replaceChildren();
    for (const name of ['empireOfficialSlug', 'empireOfficialWindow', 'empireObservedRace', 'empireRacesResult']) text(name, '');
    for (const name of ['empireValidation', 'empireRacePickerWrap']) show(name, false);
    text('empireAdminStatus', 'Session expired. Sign in again.');
    feedback('Your admin session or permission is no longer valid. Sign in again.', 'warning');
    form?.querySelectorAll('input,textarea,select,button').forEach(node => { node.disabled = true; });
  }
  async function request(url, options = {}, timeoutMs = 30000) {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetch(url, {...options, credentials: 'same-origin', cache: 'no-store',
        headers: {Accept: 'application/json', ...options.headers}, signal: controller.signal});
      if (response.status === 401 || response.status === 403) {
        clearPrivateStatus(); throw Error('Your admin session or permission is no longer valid. Sign in again.');
      }
      if (!response.headers.get('content-type')?.includes('application/json')) throw Error('The server did not return a valid response. Your draft is kept.');
      const value = await response.json();
      if (!response.ok || value.ok === false) {
        const error = Error(value.error || value.message || 'The server could not complete this request.');
        error.status = response.status; error.payload = value; throw error;
      }
      return value;
    } finally { window.clearTimeout(timeout); }
  }
  const post = (url, value, timeoutMs) => request(url, {method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf}, body: JSON.stringify(value)}, timeoutMs);

  function playerCell(row) {
    const cell = document.createElement('td'); cell.className = 'empire-player-cell';
    const name = document.createElement('span'); name.className = 'empire-player-name';
    name.textContent = String(row.username ?? ''); cell.append(name);
    const providerId = typeof row.provider_id === 'string' && row.provider_id.trim() ? row.provider_id : '';
    if (!providerId) {
      const missing = document.createElement('span'); missing.className = 'empire-id-missing';
      missing.textContent = 'ID not available'; cell.append(missing); return cell;
    }
    const identity = document.createElement('div'); identity.className = 'empire-player-id';
    const label = document.createElement('span'); label.className = 'empire-id-label'; label.textContent = 'EmpireDrop ID';
    const code = document.createElement('code'); code.dataset.empireProviderId = ''; code.textContent = providerId;
    const button = document.createElement('button'); button.type = 'button'; button.className = 'empire-copy-id';
    button.dataset.copyEmpireId = ''; button.textContent = 'Copy ID';
    button.setAttribute('aria-label', 'Copy EmpireDrop ID for ' + String(row.username ?? 'this player'));
    const status = document.createElement('span'); status.className = 'empire-copy-feedback'; status.dataset.copyFeedback = '';
    status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite'); status.setAttribute('aria-atomic', 'true');
    identity.append(label, code, button, status); cell.append(identity); return cell;
  }
  document.addEventListener('click', async event => {
    const button = event.target.closest?.('[data-copy-empire-id]');
    if (!button || expired || button.disabled) return;
    const identity = button.closest('.empire-player-id');
    const providerId = identity?.querySelector('[data-empire-provider-id]')?.textContent;
    const status = identity?.querySelector('[data-copy-feedback]');
    if (!providerId || !status) return;
    button.disabled = true; status.textContent = 'Copying ID…';
    try {
      if (!navigator.clipboard?.writeText) throw Error('Clipboard unavailable');
      await navigator.clipboard.writeText(providerId);
      if (!expired) status.textContent = 'ID copied.';
    } catch {
      if (!expired) status.textContent = 'Copy unavailable. Select the ID above to copy it manually.';
    } finally { button.disabled = expired; }
  });
  function tableRows(rows, emptyMessage) {
    const fragment = document.createDocumentFragment();
    for (const row of rows) {
      const tr = document.createElement('tr');
      const rank = document.createElement('td'); rank.textContent = String(row.source_rank || row.rank).padStart(2, '0');
      const wager = document.createElement('td'); wager.className = 'number'; wager.textContent = String(row.wager ?? '');
      tr.append(rank, playerCell(row), wager);
      fragment.append(tr);
    }
    if (!rows.length) {
      const tr = document.createElement('tr'), td = document.createElement('td');
      td.colSpan = 3; td.className = 'empty'; td.textContent = emptyMessage; tr.append(td); fragment.append(tr);
    }
    return fragment;
  }
  const tableSignatures = new WeakMap();
  function filterPublishedPlayers() {
    const query = (id('empirePlayerSearch')?.value || '').trim().toLowerCase();
    const rows = [...(id('empireAdminRows')?.children || [])].filter(row => row.querySelector('.empire-player-name'));
    let visible = 0;
    for (const row of rows) {
      const name = row.querySelector('.empire-player-name')?.textContent || '';
      const providerId = row.querySelector('[data-empire-provider-id]')?.textContent || '';
      row.hidden = !!query && !name.toLowerCase().includes(query) && !providerId.toLowerCase().includes(query);
      if (!row.hidden) visible++;
    }
    text('empirePlayerSearchStatus', query ? `${visible} of ${rows.length} players shown` : `${rows.length} confirmed players`);
    show('empirePlayerSearchEmpty', !!query && rows.length > 0 && visible === 0);
  }
  id('empirePlayerSearch')?.addEventListener('input', filterPublishedPlayers);
  function renderTableRows(container, rows, emptyMessage) {
    if (!container) return;
    const next = JSON.stringify([rows.map(row => [row.source_rank || row.rank,
      row.username ?? '', row.provider_id ?? '', row.wager ?? '']), emptyMessage]);
    // Preserve keyboard focus and manual ID selections during unchanged polls.
    if (tableSignatures.get(container) === next) return;
    container.replaceChildren(tableRows(rows, emptyMessage));
    tableSignatures.set(container, next);
    if (container.id === 'empireAdminRows') filterPublishedPlayers();
  }
  function filterHistory() {
    const query = (id('empireHistorySearch')?.value || '').trim().toLowerCase();
    let visible = 0, matches = 0;
    for (const card of id('empireHistoryList').children) {
      const wholeRace = !query || ['.archive-name', '[data-archive-slug]'].some(selector =>
        card.querySelector(selector).textContent.toLowerCase().includes(query));
      let found = 0;
      for (const row of card.querySelectorAll('tbody tr')) {
        const name = row.querySelector('.empire-player-name')?.textContent || '';
        const user = row.querySelector('[data-empire-provider-id]')?.textContent || '';
        row.hidden = !wholeRace && !name.toLowerCase().includes(query) && !user.toLowerCase().includes(query);
        if (!row.hidden && name) found++;
      }
      card.hidden = !wholeRace && !found;
      if (!card.hidden) { visible++; matches += found; }
      if (query) {
        if (!card.hasAttribute('data-prior-open')) card.dataset.priorOpen = String(card.open);
        if (!card.hidden) card.open = true;
      } else if (card.hasAttribute('data-prior-open')) {
        card.open = card.dataset.priorOpen === 'true';
        delete card.dataset.priorOpen;
      }
    }
    text('empireHistoryMatches', !query ? '' : !visible ? 'No matches in saved races.' :
      visible + (visible === 1 ? ' race' : ' races') + ' · ' + matches + (matches === 1 ? ' player' : ' players'));
  }
  id('empireHistorySearch')?.addEventListener('input', filterHistory);

  function renderHistory(history) {
    const entries = Array.isArray(history) ? history : [];
    const next = JSON.stringify(entries);
    if (next === historySignature) return;
    const list = id('empireHistoryList');
    const cards = new Map([...list.children].map(card => [card.dataset.historyKey, card]));
    text('empireHistoryCount', entries.length ? '(' + entries.length + ')' : '');
    show('empireHistoryEmpty', !entries.length);
    entries.forEach((entry, index) => {
      const key = entry.id || 'legacy-' + index;
      let card = cards.get(key);
      if (!card) {
        card = id('empireArchiveTemplate').content.firstElementChild.cloneNode(true);
        card.dataset.historyKey = key;
        card.open = index === 0;
      }
      cards.delete(key);
      const rows = Array.isArray(entry.rows) ? entry.rows : [];
      const period = entry.schedule || entry;
      const dates = period.start_et ? windowText(period) :
        [entry.provider_start_et, entry.provider_end_et].filter(Boolean).join(' → ');
      const write = (selector, value) => {
        const node = card.querySelector(selector);
        if (node.textContent !== value) node.textContent = value;
      };
      write('.archive-name', entry.provider_name || entry.race_slug || 'Saved race');
      write('.archive-summary', [entry.completed ? 'Completed' : 'Saved snapshot',
        entry.provider_end_et || period.end_et || 'Dates unavailable', rows.length + (rows.length === 1 ? ' player' : ' players')].join(' · '));
      write('[data-archive-slug]', entry.race_slug || 'Unavailable');
      write('[data-archive-number]', entry.provider_number ? ' · Edition ' + entry.provider_number : '');
      write('[data-archive-dates]', dates || 'Dates unavailable');
      write('[data-archive-checked]', 'Last confirmed ' + fmt(entry.updated_at || entry.last_success));
      write('.archive-prize-pool', poolLabel(entry.prize_pool));
      card.querySelector('[data-archive-warning]').hidden = !(entry.completed && entry.updated_at < entry.end_time);
      const link = card.querySelector('[data-archive-link]');
      link.hidden = !entry.public_ready;
      if (entry.public_ready) link.href = '/history?provider=empiredrop&race=' + encodeURIComponent(key);
      else link.removeAttribute('href');
      const verifiedUSD = entry.currency === 'USD' && entry.status === 'last_confirmed' &&
        ['automatic_discovery', 'selected_race'].includes(entry.source_mode) &&
        rows.every(row => typeof row.wager === 'string' && row.wager.startsWith('$'));
      write('thead th:last-child', verifiedUSD ? 'Wager total (USD)' : 'Wager total');
      renderTableRows(card.querySelector('tbody'), rows, 'No confirmed standings in this archive.');
      if (list.children[index] !== card) list.insertBefore(card, list.children[index] || null);
    });
    for (const stale of cards.values()) stale.remove();
    historySignature = next;
    filterHistory();
  }

  const lookup = id('empireHistoryLookup');
  id('empireHistoryPreset')?.addEventListener('click', event => {
    id('empireHistoryLink').value = event.currentTarget.dataset.link;
    id('empireHistoryLink').focus();
  });
  lookup?.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy || expired) return;
    const raceLink = id('empireHistoryLink').value.trim();
    const status = id('empireHistoryFeedback');
    const restore = freeze();
    generation++;
    const controls = [...lookup.querySelectorAll('input,button')];
    controls.forEach(node => { node.disabled = true; });
    status.hidden = false; status.className = 'notice';
    status.textContent = 'Checking the saved race with EmpireDrop…';
    try {
      const result = await post('/admin/empiredrop/history', {race_link: raceLink}, 60000);
      if (expired) return;
      id('empireHistorySearch').value = '';
      renderHistory(result.history);
      filterHistory();
      const card = [...id('empireHistoryList').children].find(node => node.dataset.historyKey === result.race);
      if (card) {
        for (const node of id('empireHistoryList').children) node.open = node === card;
        card.querySelector('summary').focus({preventScroll:true});
      }
      status.textContent = 'History saved with ' + result.count + (result.count === 1 ? ' player ID.' : ' player IDs.') +
        ' The published race is unchanged.';
      status.className = 'notice success';
    } catch (error) {
      if (!expired) {
        status.textContent = error.name === 'AbortError' ? 'Check saved history before retrying. The request timed out.' : failure(error);
        status.className = 'notice warning';
      }
    } finally {
      controls.forEach(node => { node.disabled = expired; });
      restore();
    }
  });
  function render(data) {
    if (expired || !data) return;
    published = data;
    const provider = data.provider_race || {}, schedule = data.schedule || {};
    text('empireSavedWindow', windowText(schedule));
    text('empireSavedMode', schedule.mode === 'monthly' ? 'Recurring monthly · 28th at 6 PM Eastern' : 'Selected race · custom period');
    text('empirePublishedName', provider.provider_name || 'RedHunllef Wager Race');
    text('empirePublishedSlug', provider.race_slug || data.configuration?.race_slug || 'Pending confirmation');
    text('empirePublishedPool', poolLabel(data.prize_pool));
    text('empirePublishedPlayers', Array.isArray(data.rows) ? data.rows.length : 0);
    text('empireAdminStatus', data.label || 'Awaiting a confirmed update');
    text('empireAdminConfirmed', fmt(data.updated_at));
    text('empireAdminAttempted', data.attempt_at ? fmt(data.attempt_at) : 'Not attempted');
    text('empireAdminChanged', data.changed_at ? fmt(data.changed_at) : 'No confirmed change yet');
    text('empireAdminNext', data.checking ? 'Checking now' : data.next_check ? fmt(data.next_check) : 'Scheduling');
    text('empireAdminChecking', data.checking ? 'Checking provider' : !data.running ? 'Worker not running' : data.queued_at > data.attempt_at ? 'Refresh queued for the next allowed check' : 'Automatic checks enabled');
    for (const [name, value] of [['empireError', data.error], ['empireNextAction', data.next_action]]) { text(name, value || ''); show(name, !!value); }
    text('empireNextPeriodPolicy', data.next_period_policy || (schedule.mode === 'monthly'
      ? 'The monthly window advances on the 28th. The next provider race must match its dates.'
      : 'This race keeps its exact dates when it ends. Validate the next race before publishing it.'));
    text('empireSourceMode', data.configuration?.race_slug ? 'Selected race' : 'Automatic selection');
    text('empireCurrencyNote', data.fx_note || 'USD · awaiting verified totals');
    text('empireOfficialSlug', provider.race_slug || 'Awaiting a matching race');
    text('empireOfficialWindow', provider.provider_start_et ? provider.provider_start_et + ' → ' + provider.provider_end_et : 'No provider dates confirmed yet');
    text('empireCacheDuration', String(data.effective_interval || provider.cache_duration || 90) + ' seconds');
    const source = officialURL(data.source_url);
    show('empireSourceLink', !!source); if (source && id('empireSourceLink')) id('empireSourceLink').href = source;
    const observed = data.observed_race || {};
    text('empireObservedRace', observed.provider_start_et ? 'Most recently checked provider race: ' +
      (observed.provider_name || observed.race_slug || '') + ' · ' + observed.provider_start_et + ' → ' + observed.provider_end_et : '');
    show('empireObservedRace', !!observed.provider_start_et);
    const limit = Number(data.rows_limit || provider.provider_rows_limit) || 10;
    text('empirePublishedCapacity', `${limit} leaderboard positions`);
    text('empireRowsCapacity', `Up to ${limit} positions · USD`);
    renderTableRows(id('empireAdminRows'), (Array.isArray(data.rows) ? data.rows : []).slice(0, limit),
      'No confirmed wagers for this period yet. Review the connection status above.');
    renderHistory(data.history);
    for (const node of document.querySelectorAll('[data-credential]')) {
      const item = data.configured?.[node.dataset.credential];
      if (item) node.textContent = item.configured ? item.masked : 'Not configured';
    }
    for (const node of document.querySelectorAll('[data-credential-source]')) {
      const item = data.configured?.[node.dataset.credentialSource]; if (item) node.textContent = item.source;
    }
    if (!busy && token?.value && data.configuration_token && data.configuration_token !== token.value) {
      invalidate('Published settings changed · review required');
      text('empireDraftConflict', 'Published settings changed in another session. Your draft is kept. Use “Load published settings” to review the latest version before publishing.');
      show('empireDraftConflict', true);
    }
  }
  function writePublishedDraft(data) {
    if (!form) return;
    const period = data.schedule || {};
    link.value = data.configuration?.race_slug ? data.source_url || data.configuration.race_slug : '';
    mode.value = period.mode || 'custom';
    start.value = period.start_input || ''; end.value = period.end_input || '';
    pool.value = announcedPool(data.prize_pool) ? data.prize_pool.amount : '';
    rewards.forEach(field => { field.value = data.prize_pool?.rewards_configured ? data.prize_pool.rewards_amount?.[field.dataset.empireReward] || '' : ''; });
    poolScope = scopeSignature(); show('empirePrizeScopeNotice', false); updateRewardTotals();
    token.value = data.configuration_token || token.value;
    validation = preview = null; show('empireValidation', false); show('empireDraftConflict', false);
    updateSchedulePreview(); invalidate('Published settings loaded · ready to validate');
    document.dispatchEvent(new CustomEvent('admin:saved', {detail: {form}}));
  }
  async function poll() {
    if (pending || busy || document.hidden || expired) return;
    pending = true; const begun = generation;
    try { const result = await request('/admin/empiredrop/status'); if (begun === generation && !busy) render(result); }
    catch (error) { if (!expired) text('empireAdminStatus', failure(error)); }
    finally { pending = false; }
  }
  function renderPreview(value) {
    preview = value;
    const provider = value.provider_race || {};
    show('empireValidation', true);
    text('empirePreviewName', provider.provider_name || provider.race_slug || 'Provider race');
    text('empirePreviewBadge', value.publishable ? 'Verified · ready to publish' : 'Dates or source need review');
    text('empirePreviewLocal', windowText(value.schedule));
    text('empirePreviewProvider', [provider.provider_start_et, provider.provider_end_et].filter(Boolean).join(' → ') || 'Provider dates unavailable');
    text('empirePreviewCurrency', provider.currency === 'USD' ? 'Native USD' : provider.currency || 'Unverified');
    text('empirePreviewPool', poolLabel(value.prize_pool));
    text('empirePreviewCount', Number.isInteger(value.qualified_players) ? String(value.qualified_players) : 'Not confirmed');
    text('empirePreviewLimit', provider.provider_rows_limit ? `${provider.provider_rows_limit} positions` : 'Not specified');
    text('empirePreviewCache', provider.cache_duration ? `${provider.cache_duration} seconds` : 'Not specified');
    const previewRows = Array.isArray(value.rows) ? value.rows : [];
    text('empirePreviewPlayersCount', previewRows.length ? `(${previewRows.length})` : '');
    renderTableRows(id('empirePreviewRows'), previewRows, 'No confirmed players in this preview.');
    const configuredRewards = announcedPool(value.prize_pool) && value.prize_pool.rewards_configured;
    show('empirePreviewRewards', configuredRewards);
    id('empirePreviewRewardsList')?.replaceChildren(...(configuredRewards ? Array.from({length:10}, (_, index) => {
      const item = document.createElement('li'), place = document.createElement('span'), amount = document.createElement('strong');
      place.textContent = 'Place ' + (index + 1); amount.textContent = value.prize_pool.rewards?.[String(index+1)] || '—';
      item.append(place, amount); return item;
    }) : []));
    text('empirePreviewAllocation', configuredRewards ? 'Allocated: ' + value.prize_pool.allocated_formatted + ' · matches the announced prize pool.' : '');
    text('empirePreviewMessage', value.message || (value.publishable ? 'These settings and results are ready to publish.' : 'Review the provider dates before publishing.'));
    show('empireUseProviderDates', !value.comparison?.matches && !!provider.start_input && !!provider.end_input);
  }
  form?.addEventListener('submit', async event => {
    event.preventDefault(); if (busy || expired || !form.reportValidity()) return;
    invalidate('Validating this draft…'); feedback('Checking the race, dates, USD prize pool, placement rewards, and standings.');
    const values = draft(), sent = signature(), restore = freeze();
    try {
      const result = await post('/admin/empiredrop/preview', values, 60000);
      if (sent !== signature()) { invalidate(); return; }
      renderPreview(result);
      if (result.publishable && result.validation_token) {
        validation = {token: result.validation_token, signature: sent};
        text('empireDraftStatus', 'Verified · ready to publish');
        feedback('Validation passed. Review the dates and results below, then publish when ready.', 'success');
      } else {
        text('empireDraftStatus', 'Review required · nothing published');
        feedback(result.message || 'The provider race does not match this draft. Review both windows below.', 'warning');
      }
    } catch (error) {
      if (error.payload?.provider_race) renderPreview(error.payload);
      invalidate('Validation failed · draft kept'); feedback(failure(error), 'warning');
      if (error.status === 409) { show('empireDraftConflict', true); text('empireDraftConflict', 'Published settings changed. Load their latest version before validating again.'); }
    } finally { restore(); }
  });
  id('empirePublish')?.addEventListener('click', async () => {
    if (busy || expired || !validation || validation.signature !== signature()) return;
    const values = {validation_token: validation.token, settings_token: token.value};
    const restore = freeze(); generation++;
    text('empireDraftStatus', 'Publishing verified race…'); feedback('Waiting for the server to confirm the published race.');
    try {
      const result = await post('/admin/empiredrop/publish', values);
      if (!result.state?.schedule) throw Error('Save response is incomplete. Your draft is kept; check the published race before retrying.');
      const state = {...result.state, configuration_token: result.settings_token || result.state.configuration_token};
      // Re-enable before resetting the dirty baseline: FormData omits disabled controls.
      restore(); writePublishedDraft(state); render(state);
      text('empireDraftStatus', 'Published · all changes saved'); feedback(result.message || 'Verified race published.', 'success');
      document.dispatchEvent(new CustomEvent('empiredrop:published', {detail: state}));
    } catch (error) {
      invalidate('Publish not confirmed · draft kept'); feedback(failure(error), 'warning');
      if (error.status === 409) { text('empireDraftConflict', 'Published settings or this validation changed. Load published settings, review your draft, and validate again.'); show('empireDraftConflict', true); }
    } finally { restore(); }
  });
  id('empireUseProviderDates')?.addEventListener('click', () => {
    const provider = preview?.provider_race;
    if (!provider?.start_input || !provider?.end_input) return;
    mode.value = 'custom'; start.value = provider.start_input; end.value = provider.end_input;
    if (!link.value.trim() && provider.race_slug) link.value = provider.race_slug;
    if (scopeSignature() !== poolScope) {
      clearScopedPrizes();
      if (isCurrentPreset()) pool.value = '2000.00';
    }
    notifyDraftChange({keepPrizes:true}); feedback('Provider dates copied to your draft. Review the pool and placement rewards, then validate again.');
  });
  id('empireCurrentPreset')?.addEventListener('click', () => {
    link.value = 'https://empiredrop.com/c/red/2000-code-red-leaderboard-7582tql1zt';
    mode.value = 'custom'; start.value = '2026-11-30T15:00'; end.value = '2026-12-30T19:00';
    clearScopedPrizes(); pool.value = '2000.00';
    notifyDraftChange({keepPrizes:true}); feedback('Current Red race and its $2,000.00 announced pool loaded. Placement rewards remain unset until entered. Validate before publishing.');
  });
  id('empireUseAutomatic')?.addEventListener('click', () => {
    link.value = ''; notifyDraftChange(); feedback('Automatic selection will find a supported race with these dates. Validate before publishing.');
  });
  id('empireResetMonthly')?.addEventListener('click', async () => {
    if (busy || expired) return;
    const restore = freeze();
    try {
      const result = await request('/admin/schedule-defaults');
      mode.value = 'monthly'; start.value = result.empiredrop.start_input; end.value = result.empiredrop.end_input;
      clearScopedPrizes();
      restore(); notifyDraftChange({keepPrizes:true}); feedback('Monthly template loaded with no carried prize pool or rewards. Validate its provider match before publishing.');
    } catch (error) { feedback(failure(error), 'warning'); }
    finally { restore(); }
  });
  id('empireReloadPublished')?.addEventListener('click', async () => {
    if (busy || expired) return;
    const restore = freeze(); generation++;
    try { const result = await request('/admin/empiredrop/status'); restore(); writePublishedDraft(result); render(result); feedback('Latest published settings loaded.'); }
    catch (error) { feedback(failure(error), 'warning'); }
    finally { restore(); }
  });
  id('empireDiscoverRaces')?.addEventListener('click', async () => {
    if (busy || expired) return;
    const values = draft(), restore = freeze(); text('empireRacesResult', 'Finding running EmpireDrop races for this draft…');
    try {
      const result = await post('/admin/empiredrop/races', values, 60000);
      const races = Array.isArray(result.races) ? result.races : [], picker = id('empireRacePicker');
      picker.replaceChildren(new Option('Choose a race', ''));
      for (const item of races) {
        const dates = [item.start_et || item.start_date, item.end_et || item.end_date].filter(Boolean).join(' → ');
        const option = new Option([item.name || item.slug, item.currency, dates,
          item.compatible === false ? 'Unsupported race' : item.matches_schedule ? 'Dates match' : 'Different dates · review available'].filter(Boolean).join(' · '), item.slug);
        option.disabled = item.compatible === false; picker.add(option);
      }
      show('empireRacePickerWrap', races.length > 0);
      text('empireRacesResult', races.length ? `${races.length} running race${races.length === 1 ? '' : 's'} found. Choose one to validate its dates.` : 'No running races returned. Check the EmpireDrop partner dashboard.');
    } catch (error) { text('empireRacesResult', failure(error)); }
    finally { restore(); }
  });
  id('empireRacePicker')?.addEventListener('change', event => {
    if (!event.target.value) return; link.value = event.target.value; notifyDraftChange();
    feedback('Race selected in this draft. Validate to see its dates and standings.');
  });
  id('empireUseRewardsTotal')?.addEventListener('click', () => {
    const amounts = rewards.map(field => cents(field.value));
    if (busy || expired || amounts.length !== 10 || amounts.some(value => value === null || !Number.isFinite(value))) return;
    pool.value = (amounts.reduce((sum,value) => sum+value,0) / 100).toFixed(2);
    notifyDraftChange({keepPrizes:true}); feedback('The prize pool now matches your ten placement rewards. Validate the draft before publishing.');
  });
  document.addEventListener('empiredrop:refresh-requested', poll);
  document.addEventListener('admin:expired', clearPrivateStatus);
  document.addEventListener('admin:saved', event => {
    if (event.detail.form?.id === 'empireKeysForm') { invalidate('Credentials changed · validate again'); poll(); }
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  try { render(JSON.parse(id('empirePublished').dataset.state)); } catch { /* Keep the server-rendered state. */ }
  updateSchedulePreview(); updateRewardTotals();
  window.setInterval(poll, 15000);
  poll();
})();
