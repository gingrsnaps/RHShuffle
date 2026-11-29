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
      ? 'EmpireDrop · referral code red · independent monthly Top 15.' : shuffleDescription;
    if (id('shuffleRaceClock')) id('shuffleRaceClock').hidden = isEmpire();
    if (id('empireRaceClock')) id('empireRaceClock').hidden = !isEmpire();
    const status = document.querySelector('#leaderboard > .section-title .source-status');
    if (status) status.hidden = isEmpire();
    renderCountdown();
  }
  function select(tab, focus=false) {
    for (const item of tabs) {
      const active = item === tab;
      item.setAttribute('aria-selected',String(active)); item.tabIndex = active ? 0 : -1;
      item.classList.toggle('active',active);
      const panel = id(item.getAttribute('aria-controls')); if (panel) panel.hidden = !active;
    }
    setHero(); if (focus) tab.focus();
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
  function render(board) {
    if (!board || !Array.isArray(board.rows)) return;
    if (Number.isFinite(Number(board.server_time))) clockOffsetMs = Number(board.server_time)*1000-Date.now();
    if (board.shuffle_site?.race_description) shuffleDescription = String(board.shuffle_site.race_description);
    schedule = board.schedule || schedule;
    const rows = new Map(board.rows.map(row=>[Number(row.rank),row]));
    for(let rank=1;rank<=15;rank++){
      const record=rows.get(rank);
      const name=document.querySelector(rank<=3?`[data-empire-name="${rank}"]`:`[data-empire-row-name="${rank}"]`);
      const wager=document.querySelector(rank<=3?`[data-empire-wager="${rank}"]`:`[data-empire-row-wager="${rank}"]`);
      if(name)name.textContent=record?.username||'Open position';
      if(wager)wager.textContent=record?.wager||'—';
      const badge=rank<=3?name?.closest('.podium-card')?.querySelector('.placement'):name?.closest('tr')?.querySelector('.rank');
      if(badge)badge.textContent=String(record?.source_rank||rank).padStart(2,'0');
    }
    setText('empireMessage',board.label||'Awaiting EmpireDrop');
    setText('empireChecked',board.updated_at?'Last verified: '+eastern(board.updated_at):'No verified updates yet');
    setText('empireNext',board.next_check?'Next check: '+eastern(board.next_check):'Next check pending');
    setText('empireRaceMode',schedule?.mode==='monthly'?'Monthly · 28th at 6 PM ET':'Custom dates · Eastern Time');
    setText('empireFxNote',board.fx_note||'USD totals · source rate unavailable');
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
  select(shuffleTab);
})();
