/* RedHunllef dual leaderboard: sanitized data only. Server is the source of truth. */
(() => {
  'use strict';
  const id = name => document.getElementById(name);
  const shuffleTab = id('shuffleTab'), empireTab = id('empireTab');
  if (!shuffleTab || !empireTab) return;
  const tabs = [shuffleTab, empireTab];
  const description = id('raceDescription');
  let shuffleDescription = description?.textContent || '';
  let clockOffsetMs = 0, schedule = null;
  const isEmpire = () => empireTab.getAttribute('aria-selected') === 'true';
  const eastern = unix => unix ? new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', month: 'short', day: 'numeric', year: 'numeric',
    hour: 'numeric', minute: '2-digit', timeZoneName: 'short'
  }).format(new Date(unix * 1000)) : 'No confirmed update';
  const setText = (name, value) => { const element = id(name); if (element && element.textContent !== String(value)) element.textContent = String(value); };
  const parts = left => `${Math.floor(left/86400)}d ${String(Math.floor(left/3600)%24).padStart(2,'0')}h ${String(Math.floor(left/60)%60).padStart(2,'0')}m ${String(left%60).padStart(2,'0')}s`;

  function renderCountdown() {
    if (!schedule || !Number.isFinite(Number(schedule.start_time)) || !Number.isFinite(Number(schedule.end_time))) {
      setText('empireCountdown', 'Race dates unavailable'); setText('empireClockLabel','RACE SCHEDULE'); return;
    }
    const now = (Date.now()+clockOffsetMs)/1000;
    const start = Number(schedule.start_time), end = Number(schedule.end_time);
    const phase = !start || end <= start ? 'unconfigured' : now < start ? 'upcoming' : now >= end ? 'ended' : 'active';
    const remaining = Math.max(0, Math.ceil((phase === 'upcoming' ? start : end)-now));
    setText('empireCountdown',phase==='unconfigured'?'Set race dates':phase==='ended'?'Race complete':parts(remaining));
    setText('empireClockLabel',phase==='upcoming'?'STARTS IN':phase==='active'?'RACE ENDS IN':'RACE SCHEDULE');
    setText('empireRaceBadge',phase.charAt(0).toUpperCase()+phase.slice(1));
    if (id('empireRaceBadge')) id('empireRaceBadge').className = 'badge state-'+phase;
    setText('empireRaceWindow',start ? eastern(start)+' → '+eastern(end) : 'Set dates in EmpireDrop administration');
  }
  function setHero() {
    // These exact header words apply to BOTH tabs, even after /public-state updates.
    setText('raceTitle', 'RedHunllef Wager Race');
    if (description) description.textContent = isEmpire()
      ? 'EmpireDrop · code Red · ' + (schedule?.mode === 'custom' ? 'custom race' : 'monthly race') + ' · USD wagers.' : shuffleDescription;
    if (id('shuffleRaceClock')) id('shuffleRaceClock').hidden = isEmpire();
    if (id('empireRaceClock')) id('empireRaceClock').hidden = !isEmpire();
    const status = document.querySelector('#leaderboard > .section-title .source-status');
    if (status) status.hidden = isEmpire();
    renderCountdown();
  }
  function select(tab, focus=false, updateURL=true) {
    for (const item of tabs) {
      const active = item === tab;
      item.setAttribute('aria-selected',String(active)); item.tabIndex = active ? 0 : -1;
      item.classList.toggle('active',active);
      const panel = id(item.getAttribute('aria-controls')); if (panel) panel.hidden = !active;
    }
    setHero(); if (focus) tab.focus();
    if (updateURL) {
      const url = new URL(window.location.href);
      if (tab === empireTab) url.searchParams.set('provider', 'empiredrop');
      else url.searchParams.delete('provider');
      url.hash = 'leaderboard';
      window.history.replaceState(window.history.state, '', url);
    }
  }
  tabs.forEach((tab,index) => {
    tab.addEventListener('click',()=>select(tab));
    tab.addEventListener('keydown',event=>{
      if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === 'Home'?0:event.key === 'End'?1:(index+(event.key==='ArrowRight'?1:-1)+2)%2;
      select(tabs[next],true);
    });
  });
  function makeNode(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  }
  function makePosition(rank) {
    const position = makeNode(rank <= 3 ? 'article' : 'tr', rank <= 3 ? 'podium-card place-' + rank : '');
    position.dataset.empirePosition = String(rank);
    if (rank <= 3) {
      const heading = makeNode('div', 'podium-top');
      heading.append(makeNode('span', 'placement', String(rank).padStart(2, '0')),
        makeNode('span', 'eyebrow', rank === 1 ? 'LEADING THE RACE' : rank === 2 ? 'SECOND PLACE' : 'THIRD PLACE'));
      const name = makeNode('strong', 'podium-name', 'Open position');
      name.dataset.empireName = String(rank);
      const values = makeNode('div', 'podium-values'), amount = makeNode('div');
      const wager = makeNode('strong', '', '—');
      wager.dataset.empireWager = String(rank);
      amount.append(makeNode('small', '', 'EMPIREDROP WAGER · USD'), wager);
      const reward = makeNode('div'), prize = makeNode('strong', 'accent', '—');
      prize.dataset.empirePrize = String(rank);
      reward.append(makeNode('small', '', 'PLACE REWARD · USD'), prize);
      values.append(amount, reward); position.append(heading, name, values);
    } else {
      const name = makeNode('td', '', 'Open position'), wager = makeNode('td', 'number', '—');
      name.dataset.empireRowName = String(rank); wager.dataset.empireRowWager = String(rank);
      const prize = makeNode('td', 'number accent', '—'); prize.dataset.empireRowPrize = String(rank);
      position.append(makeNode('td', 'rank', String(rank).padStart(2, '0')), name, wager, prize);
    }
    return position;
  }
  function renderCapacity(board) {
    const raw = Number(board.rows_limit || board.provider_race?.provider_rows_limit);
    const capacity = Number.isSafeInteger(raw) && raw > 0 ? raw : 0;
    // Respect the verified capacity, bounded like the backend. Missing capacity
    // adds no guessed slots; Shuffle's separate 15-place board is unchanged.
    const limit = Math.min(100, capacity || board.rows.length);
    const podium = id('empirePodium'), body = id('empireRows');
    for (const container of [podium, body]) {
      if (!container) continue;
      for (const item of container.querySelectorAll('[data-empire-position]')) {
        if (Number(item.dataset.empirePosition) > limit) item.remove();
      }
    }
    for (const rank of [2, 1, 3]) {
      if (rank <= limit && podium && !podium.querySelector(`[data-empire-position="${rank}"]`)) {
        podium.append(makePosition(rank));
      }
    }
    // Keep the visual 2 / 1 / 3 order if capacity increases after an empty state.
    if (podium) {
      for (const rank of [2, 1, 3]) {
        const position = podium.querySelector(`[data-empire-position="${rank}"]`);
        if (position) podium.append(position);
      }
      podium.hidden = !limit;
      podium.dataset.positions = String(Math.min(3, limit));
    }
    for (let rank = 4; rank <= limit; rank++) {
      if (body && !body.querySelector(`[data-empire-position="${rank}"]`)) body.append(makePosition(rank));
    }
    const table = id('empireTableWrap');
    if (table) {
      table.hidden = limit < 4;
      table.setAttribute('aria-label', `EmpireDrop positions 4 through ${limit}`);
    }
    setText('empireTab', capacity ? 'EmpireDrop · Top ' + limit : 'EmpireDrop');
    setText('empirePositions', capacity ? (capacity > limit ? `Top ${limit} of ${capacity} positions` : `${capacity} leaderboard positions`) : 'Awaiting race capacity');
    return limit;
  }
  function renderSource(board) {
    const link = id('empireSourceLink');
    if (!link) return;
    let url;
    try {
      url = new URL(board.source_url);
      if (url.origin !== 'https://empiredrop.com' || url.username || url.password ||
          !/^\/c\/red\/[a-z0-9][a-z0-9-]{0,127}\/?$/.test(url.pathname)) url = null;
    } catch { url = null; }
    link.hidden = !url;
    if (url) { url.search = ''; url.hash = ''; link.href = url.href; }
    else link.removeAttribute('href');
  }
  function renderPrizePool(board) {
    const pool = board.prize_pool;
    const announced = pool?.announced === true && pool.currency === 'USD' &&
      typeof pool.formatted === 'string' && pool.formatted.length > 0;
    // The backend scopes the announcement to the published race. Missing or
    // cleared announcements replace the previous amount on every update.
    setText('empirePrizeAmount', announced ? pool.formatted : 'Not announced');
    if (id('empirePrizeSummary')) id('empirePrizeSummary').dataset.announced = String(announced);
  }
  function render(board) {
    if (!board || !Array.isArray(board.rows)) return;
    if (Number.isFinite(Number(board.server_time))) clockOffsetMs = Number(board.server_time)*1000-Date.now();
    if (board.shuffle_site?.race_description) shuffleDescription = String(board.shuffle_site.race_description);
    schedule = board.schedule || schedule;
    const limit = renderCapacity(board);
    const rows = new Map(board.rows.map(row=>[Number(row.rank),row]));
    const pool = board.prize_pool;
    const rewards = pool?.rewards_configured === true && pool.currency === 'USD' &&
      pool.rewards && typeof pool.rewards === 'object' && !Array.isArray(pool.rewards) ? pool.rewards : {};
    for(let rank=1;rank<=limit;rank++){
      const record=rows.get(rank);
      const name=document.querySelector(rank<=3?`[data-empire-name="${rank}"]`:`[data-empire-row-name="${rank}"]`);
      const wager=document.querySelector(rank<=3?`[data-empire-wager="${rank}"]`:`[data-empire-row-wager="${rank}"]`);
      const prize=document.querySelector(rank<=3?`[data-empire-prize="${rank}"]`:`[data-empire-row-prize="${rank}"]`);
      if(name)name.textContent=record?.username||'Open position';
      if(wager)wager.textContent=record?.wager||'—';
      const sourceRank=String(record?.source_rank || record?.rank || rank);
      if(prize)prize.textContent=Object.hasOwn(rewards,sourceRank) && typeof rewards[sourceRank]==='string'
        ? rewards[sourceRank] : '—';
      const badge=rank<=3?name?.closest('.podium-card')?.querySelector('.placement'):name?.closest('tr')?.querySelector('.rank');
      if(badge)badge.textContent=String(record?.source_rank||rank).padStart(2,'0');
    }
    setText('empireMessage',board.label||'Awaiting EmpireDrop');
    setText('empireChecked',board.updated_at?'Last verified: '+eastern(board.updated_at):'No verified updates yet');
    setText('empireNext',board.next_check?'Next check: '+eastern(board.next_check):'Next check pending');
    setText('empireRaceMode',schedule?.mode==='monthly'?'Monthly · 28th at 6 PM ET':'Custom dates · Eastern Time');
    setText('empireDescription', 'The ' + (schedule?.mode === 'monthly' ? 'monthly' : 'custom') + ' EmpireDrop race for players using code Red. All wager totals are displayed in USD.');
    setText('empireRewardsNote', Object.keys(rewards).length
      ? 'Players tied at the same provider place share that place’s reward.'
      : 'Placement rewards have not been set.');
    setText('empireFxNote',board.fx_note||'Awaiting verified USD totals');
    const cache = Number(board.provider_race?.cache_duration);
    if (id('empireProviderCache')) id('empireProviderCache').hidden = !Number.isFinite(cache) || cache <= 0;
    if (cache > 0) setText('empireProviderCache', `Provider cache: ${cache} seconds`);
    renderPrizePool(board);
    renderSource(board);
    setHero();
  }
  document.addEventListener('empiredrop:update',event=>render(event.detail));
  try {
    const boot=JSON.parse(document.body.dataset.bootstrap||'{}');
    const data={...boot.empiredrop,shuffle_site:boot.site,server_time:boot.server_time};
    render(data);
  } catch { /* Server-rendered error state stays visible if bootstrap fails. */ }
  window.setInterval(()=>{if(!document.hidden) renderCountdown();},1000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)renderCountdown();});
  const initialTab = () => new URL(window.location.href).searchParams.get('provider') === 'empiredrop' ? empireTab : shuffleTab;
  select(initialTab(), false, false);
  window.addEventListener('popstate', () => select(initialTab(), false, false));
})();
