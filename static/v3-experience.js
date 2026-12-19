/* RedHunllef v3 Interactive Experience Engine
   100% CSP-compliant, zero external dependencies, progressive enhancement. */
(() => {
  'use strict';

  const THEMES = ['obsidian', 'oled', 'light'];
  const THEME_LABELS = { obsidian: 'Obsidian', oled: 'OLED', light: 'Light' };

  const parseUsd = (text) => {
    const cleaned = String(text || '').replace(/[^0-9.-]/g, '');
    if (!cleaned) return null;
    const n = Number(cleaned);
    return Number.isFinite(n) ? n : null;
  };

  const fmtUsd = (amount) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(amount);

  const showToast = (msg) => {
    const node = document.getElementById('toast');
    if (!node) return;
    node.textContent = msg;
    node.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => { node.hidden = true; }, 3200);
  };

  /* ---------- 1. Multi-Theme Controller (Obsidian / OLED / Light) ---------- */
  const applyTheme = (theme) => {
    const next = THEMES.includes(theme) ? theme : 'obsidian';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('rh_theme', next); } catch {}
    const btn = document.getElementById('themeCycleBtn');
    if (btn) btn.textContent = 'Theme: ' + THEME_LABELS[next];
  };

  try {
    const saved = localStorage.getItem('rh_theme');
    if (saved && THEMES.includes(saved)) applyTheme(saved);
  } catch {}

  const cycleTheme = () => {
    const cur = document.documentElement.dataset.theme || 'obsidian';
    const next = THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length];
    applyTheme(next);
    showToast('Theme switched to ' + THEME_LABELS[next]);
  };

  /* ---------- 2. Header Controls (Cmd+K Trigger + Theme Toggle) ---------- */
  const initHeaderTools = () => {
    const nav = document.querySelector('.site-header nav');
    if (!nav || document.getElementById('cmdkTrigger')) return;

    const cmdBtn = document.createElement('button');
    cmdBtn.type = 'button';
    cmdBtn.id = 'cmdkTrigger';
    cmdBtn.className = 'header-tool-btn';
    cmdBtn.setAttribute('aria-label', 'Open command palette');
    const lbl = document.createElement('span');
    lbl.textContent = 'Search';
    const kbd = document.createElement('kbd');
    kbd.textContent = navigator.platform?.toLowerCase().includes('mac') ? '⌘K' : 'Ctrl K';
    cmdBtn.append(lbl, kbd);

    const themeBtn = document.createElement('button');
    themeBtn.type = 'button';
    themeBtn.id = 'themeCycleBtn';
    themeBtn.className = 'header-tool-btn';
    themeBtn.textContent = 'Theme: ' + THEME_LABELS[document.documentElement.dataset.theme || 'obsidian'];
    themeBtn.addEventListener('click', cycleTheme);

    nav.prepend(cmdBtn, themeBtn);
  };

  /* ---------- 3. Copy Code RED Button ---------- */
  document.addEventListener('click', async (event) => {
    const btn = event.target.closest('[data-copy-code]');
    if (!btn) return;
    const code = btn.dataset.copyCode || 'Red';
    try {
      await navigator.clipboard.writeText(code);
      showToast(`Code "${code}" copied to clipboard.`);
    } catch {
      showToast(`Use affiliate code: ${code}`);
    }
  });

  /* ---------- 4. Kick Live Broadcast Theater Bar ---------- */
  const initKickBar = () => {
    const bar = document.getElementById('kickLiveBar');
    if (!bar) return;
    let channelSlug = 'redhunllef';
    let drawerOpen = false;

    const renderStream = (stream, site) => {
      if (site?.kick_channel_slug) channelSlug = site.kick_channel_slug;
      const live = Boolean(stream?.available && stream?.live);
      bar.hidden = !live;
      if (!live) return;
      const titleEl = document.getElementById('kickBarTitle');
      const statsEl = document.getElementById('kickBarStats');
      const watchEl = document.getElementById('kickBarWatch');
      if (titleEl) titleEl.textContent = stream.title || 'Live on Kick';
      const bits = [];
      if (Number.isFinite(Number(stream.viewers)) && Number(stream.viewers) > 0) {
        bits.push(Number(stream.viewers).toLocaleString() + ' watching');
      }
      if (stream.category) bits.push(stream.category);
      if (statsEl) statsEl.textContent = bits.join(' · ') || 'Streaming now';
      if (watchEl && site?.stream_url) watchEl.href = site.stream_url;
    };

    const toggleBtn = document.getElementById('kickTogglePlayer');
    const drawer = document.getElementById('kickEmbedDrawer');
    toggleBtn?.addEventListener('click', () => {
      if (!drawer) return;
      drawerOpen = !drawerOpen;
      drawer.hidden = !drawerOpen;
      toggleBtn.textContent = drawerOpen ? 'Hide stream preview' : 'Preview stream';
      if (drawerOpen && !drawer.querySelector('iframe')) {
        const iframe = document.createElement('iframe');
        iframe.className = 'kick-embed-frame';
        iframe.src = 'https://player.kick.com/' + encodeURIComponent(channelSlug);
        iframe.title = 'RedHunllef Kick live stream';
        iframe.allowFullscreen = true;
        drawer.append(iframe);
      } else if (!drawerOpen) {
        drawer.replaceChildren();
      }
    });

    try {
      const boot = JSON.parse(document.body.dataset.bootstrap || '{}');
      renderStream(boot.stream, boot.site);
    } catch {}
    document.addEventListener('empiredrop:update', () => {
      // Refresh bar if stream state changed via /public-state
      const statusText = document.getElementById('streamStatus')?.textContent || '';
      if (statusText.includes('Live on Kick')) bar.hidden = false;
    });
  };

  /* ---------- 5. Canvas Shareable Rank Card PNG Generator ---------- */
  const downloadRankCard = (entry, provider) => {
    const canvas = document.createElement('canvas');
    canvas.width = 1200;
    canvas.height = 630;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Background obsidian gradient
    const bg = ctx.createLinearGradient(0, 0, 1200, 630);
    bg.addColorStop(0, '#09090e');
    bg.addColorStop(1, '#14141f');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, 1200, 630);

    // Subtle crimson spotlight glow
    const glow = ctx.createRadialGradient(220, 120, 20, 220, 120, 560);
    glow.addColorStop(0, 'rgba(244, 63, 94, 0.28)');
    glow.addColorStop(1, 'rgba(244, 63, 94, 0)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, 1200, 630);

    // Outer hairline card frame
    ctx.strokeStyle = 'rgba(255,255,255,0.12)';
    ctx.lineWidth = 2;
    ctx.strokeRect(44, 44, 1112, 542);

    // Top crimson accent bar
    ctx.fillStyle = '#f43f5e';
    ctx.fillRect(44, 44, 1112, 6);

    // Eyebrow & branding
    ctx.fillStyle = '#fb7185';
    ctx.font = '700 22px Inter, system-ui, sans-serif';
    ctx.fillText(`REDHUNLLEF WAGER RACE  ·  ${provider.toUpperCase()}  ·  CODE RED`, 96, 122);

    // Big Rank Badge
    ctx.fillStyle = '#f43f5e';
    ctx.font = '800 118px Inter, system-ui, sans-serif';
    ctx.fillText(`#${String(entry.rank).padStart(2, '0')}`, 92, 265);

    // Player Name
    ctx.fillStyle = '#f7f7fb';
    ctx.font = '800 66px Inter, system-ui, sans-serif';
    ctx.fillText(entry.name || 'Open position', 340, 248);

    // Divider
    ctx.strokeStyle = 'rgba(255,255,255,0.1)';
    ctx.beginPath();
    ctx.moveTo(96, 330);
    ctx.lineTo(1104, 330);
    ctx.stroke();

    // Wager & Prize columns
    ctx.fillStyle = '#8e91a5';
    ctx.font = '600 22px Inter, system-ui, sans-serif';
    ctx.fillText(provider === 'Shuffle' ? 'WEIGHTED WAGER (USD)' : 'WAGER TOTAL (USD)', 96, 392);
    ctx.fillText('PLACE REWARD (USD)', 640, 392);

    ctx.fillStyle = '#ffffff';
    ctx.font = '800 58px Inter, system-ui, sans-serif';
    ctx.fillText(entry.wagerStr || '—', 96, 464);

    ctx.fillStyle = '#fb7185';
    ctx.fillText(entry.prizeStr || '—', 640, 464);

    // Footer
    ctx.fillStyle = '#8e91a5';
    ctx.font = '500 20px Inter, system-ui, sans-serif';
    ctx.fillText('Verified live standings · Usernames protected · Play responsibly (18+)', 96, 545);

    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `redhunllef-${provider.toLowerCase()}-rank-${entry.rank}.png`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      showToast(`Rank #${entry.rank} share card downloaded.`);
    }, 'image/png');
  };

  /* ---------- 6. Public Leaderboard Engine (Progress, Depth Bars, Deltas, Pin, Simulator, TZ) ---------- */
  let publicStateApi = null;

  const initPublicSuite = () => {
    const boardSection = document.getElementById('leaderboard');
    const tabsEl = boardSection?.querySelector('.provider-tabs');
    if (!boardSection || !tabsEl) return;

    let windows = { shuffle: null, empiredrop: null };
    try {
      const boot = JSON.parse(document.body.dataset.bootstrap || '{}');
      if (boot.site?.start_time && boot.site?.end_time) {
        windows.shuffle = { start: boot.site.start_time, end: boot.site.end_time };
      }
      if (boot.empiredrop?.schedule?.start_time && boot.empiredrop?.schedule?.end_time) {
        windows.empiredrop = {
          start: boot.empiredrop.schedule.start_time,
          end: boot.empiredrop.schedule.end_time,
        };
      }
    } catch {}

    // --- Race Progress Scrubber Bar updater ---
    const updateProgress = (prefix, pair, nowSec) => {
      const fill = document.getElementById(prefix + 'ProgressFill');
      const pctEl = document.getElementById(prefix + 'ProgressPct');
      const labelEl = document.getElementById(prefix + 'ProgressLabel');
      const card = document.getElementById(prefix + 'RaceClock');
      if (!fill || !pair?.start || !pair?.end || pair.end <= pair.start) return;
      const total = pair.end - pair.start;
      const elapsed = Math.max(0, Math.min(total, nowSec - pair.start));
      const pct = Math.round((elapsed / total) * 1000) / 10;
      fill.style.width = pct + '%';
      if (pctEl) pctEl.textContent = pct.toFixed(1) + '% elapsed';
      const remaining = pair.end - nowSec;
      const sprint = nowSec >= pair.start && remaining > 0 && remaining <= 86400;
      if (card) card.classList.toggle('is-sprint', sprint);
      if (labelEl) {
        labelEl.textContent = nowSec < pair.start ? 'Scheduled'
          : nowSec >= pair.end ? 'Window closed'
          : sprint ? 'Final 24h sprint' : 'Race progress';
      }
    };

    document.addEventListener('race:tick', (e) => {
      const nowSec = e.detail?.now || Date.now() / 1000;
      updateProgress('shuffle', windows.shuffle, nowSec);
      updateProgress('empire', windows.empiredrop, nowSec);
      updatePinnedTitle();
    });
    updateProgress('shuffle', windows.shuffle, Date.now() / 1000);
    updateProgress('empire', windows.empiredrop, Date.now() / 1000);

    // --- Utility Bar (Find My Rank + Timezone Switcher) ---
    const bar = document.createElement('div');
    bar.className = 'utility-bar';
    bar.setAttribute('role', 'region');
    bar.setAttribute('aria-label', 'Leaderboard tools');

    const searchWrap = document.createElement('div');
    searchWrap.className = 'search-field';
    const input = document.createElement('input');
    input.type = 'search';
    input.id = 'playerSearchInput';
    input.placeholder = 'Find player prefix or rank (e.g. ab or #5)...';
    input.setAttribute('aria-label', 'Find player or rank on active leaderboard');
    const kbd = document.createElement('span');
    kbd.className = 'search-kbd';
    kbd.textContent = '/';
    kbd.setAttribute('aria-hidden', 'true');
    searchWrap.append(input, kbd);

    const actions = document.createElement('div');
    actions.className = 'utility-actions';
    const tzBtn = document.createElement('button');
    tzBtn.type = 'button';
    tzBtn.className = 'button tz-toggle';
    tzBtn.id = 'timezoneToggle';
    tzBtn.dataset.tzMode = 'et';
    tzBtn.textContent = 'Times: Eastern (ET)';
    tzBtn.setAttribute('aria-pressed', 'false');
    actions.append(tzBtn);

    bar.append(searchWrap, actions);

    const gapBanner = document.createElement('div');
    gapBanner.className = 'gap-banner';
    gapBanner.id = 'playerGapBanner';
    gapBanner.setAttribute('role', 'status');
    gapBanner.setAttribute('aria-live', 'polite');
    gapBanner.hidden = true;
    tabsEl.after(bar, gapBanner);

    const activeProvider = () =>
      document.getElementById('empireTab')?.getAttribute('aria-selected') === 'true'
        ? 'empiredrop'
        : 'shuffle';

    const collectEntries = (provider) => {
      const entries = [];
      if (provider === 'shuffle') {
        document.querySelectorAll('#shuffleBoard [data-rank]').forEach((el) => {
          const rank = Number(el.dataset.rank);
          const nameNode = el.querySelector('[data-name]');
          const wagerStr = el.querySelector('[data-wager]')?.textContent?.trim() || '—';
          const prizeStr = el.querySelector('[data-prize]')?.textContent?.trim() || '—';
          entries.push({
            rank,
            name: nameNode?.textContent?.trim() || '',
            wager: parseUsd(wagerStr),
            prize: parseUsd(prizeStr),
            wagerStr,
            prizeStr,
            el,
            nameNode,
          });
        });
      } else {
        document.querySelectorAll('#empireBoard [data-empire-position]').forEach((el) => {
          const rank = Number(el.dataset.empirePosition);
          const nameNode =
            el.querySelector(`[data-empire-name="${rank}"]`) ||
            el.querySelector(`[data-empire-row-name="${rank}"]`);
          const wagerStr = (
            el.querySelector(`[data-empire-wager="${rank}"]`) ||
            el.querySelector(`[data-empire-row-wager="${rank}"]`)
          )?.textContent?.trim() || '—';
          const prizeStr = (
            el.querySelector(`[data-empire-prize="${rank}"]`) ||
            el.querySelector(`[data-empire-row-prize="${rank}"]`)
          )?.textContent?.trim() || '—';
          entries.push({
            rank,
            name: nameNode?.textContent?.trim() || '',
            wager: parseUsd(wagerStr),
            prize: parseUsd(prizeStr),
            wagerStr,
            prizeStr,
            el,
            nameNode,
          });
        });
      }
      return entries.sort((a, b) => a.rank - b.rank);
    };

    // --- Pin/Watch Position state ---
    let pinned = null;
    try { pinned = JSON.parse(localStorage.getItem('rh_pinned') || 'null'); } catch {}
    const baseTitle = document.title;

    const updatePinnedTitle = () => {
      if (!pinned) {
        if (document.title !== baseTitle) document.title = baseTitle;
        return;
      }
      const entries = collectEntries(pinned.provider);
      const item = entries.find((e) => e.rank === pinned.rank);
      if (item) {
        document.title = `#${item.rank} (${item.wagerStr}) · RedHunllef`;
      }
    };

    const togglePin = (provider, rank) => {
      if (pinned && pinned.provider === provider && pinned.rank === rank) {
        pinned = null;
        try { localStorage.removeItem('rh_pinned'); } catch {}
        showToast('Unpinned position.');
      } else {
        pinned = { provider, rank };
        try { localStorage.setItem('rh_pinned', JSON.stringify(pinned)); } catch {}
        showToast(`Watching #${rank} on ${provider === 'shuffle' ? 'Shuffle' : 'EmpireDrop'}.`);
      }
      decorateBoard(provider);
      updatePinnedTitle();
    };

    // --- Decorate Podium Lead/Gaps, Table Depth Bars, and Micro Actions (Pin + Share PNG) ---
    const decorateBoard = (provider) => {
      const entries = collectEntries(provider);
      const leader = entries.find((e) => e.rank === 1 && e.wager !== null);
      const runnerUp = entries.find((e) => e.rank === 2 && e.wager !== null);
      const maxWager = leader?.wager && leader.wager > 0 ? leader.wager : 0;
      const providerLabel = provider === 'shuffle' ? 'Shuffle' : 'EmpireDrop';

      for (const entry of entries) {
        const isPinned = Boolean(pinned && pinned.provider === provider && pinned.rank === entry.rank);
        entry.el.classList.toggle('is-pinned', isPinned);

        if (entry.el.tagName === 'TR') {
          const pct = maxWager > 0 && entry.wager !== null
            ? Math.max(2, Math.min(100, (entry.wager / maxWager) * 100))
            : 0;
          entry.el.style.setProperty('--bar-pct', pct.toFixed(1) + '%');
        } else if (entry.el.classList.contains('podium-card')) {
          let delta = entry.el.querySelector('.podium-delta');
          if (!delta) {
            delta = document.createElement('div');
            delta.className = 'podium-delta';
            entry.el.querySelector('.podium-name')?.after(delta);
          }
          if (entry.rank === 1 && leader && runnerUp) {
            const lead = Math.max(0, leader.wager - runnerUp.wager);
            delta.textContent = lead > 0 ? `Leading #2 by +${fmtUsd(lead)}` : 'Tied for #1';
          } else if (entry.rank > 1 && leader && entry.wager !== null) {
            const behind = Math.max(0, leader.wager - entry.wager);
            delta.textContent = behind > 0 ? `${fmtUsd(behind)} behind #1` : 'Tied with #1';
          } else {
            delta.textContent = '';
          }
        }

        // Attach subtle Pin & Share Card micro-buttons once per row/card
        const host = entry.el.classList.contains('podium-card')
          ? entry.el.querySelector('.podium-top')
          : entry.nameNode?.parentElement;
        if (host && !host.querySelector('.row-micro-actions')) {
          const wrap = document.createElement('span');
          wrap.className = entry.el.classList.contains('podium-card')
            ? 'row-micro-actions podium-card-actions'
            : 'row-micro-actions';

          const pinBtn = document.createElement('button');
          pinBtn.type = 'button';
          pinBtn.className = 'micro-btn';
          pinBtn.dataset.pinBtn = '1';
          pinBtn.textContent = isPinned ? 'Watching' : 'Watch';
          pinBtn.setAttribute('aria-pressed', String(isPinned));
          pinBtn.addEventListener('click', () => togglePin(provider, entry.rank));

          const shareBtn = document.createElement('button');
          shareBtn.type = 'button';
          shareBtn.className = 'micro-btn';
          shareBtn.textContent = 'Card';
          shareBtn.setAttribute('aria-label', `Download share card for rank ${entry.rank}`);
          shareBtn.addEventListener('click', () => {
            const latest = collectEntries(provider).find((x) => x.rank === entry.rank) || entry;
            downloadRankCard(latest, providerLabel);
          });

          wrap.append(pinBtn, shareBtn);
          host.append(wrap);
        } else if (host) {
          const pinBtn = host.querySelector('[data-pin-btn]');
          if (pinBtn) {
            pinBtn.textContent = isPinned ? 'Watching' : 'Watch';
            pinBtn.setAttribute('aria-pressed', String(isPinned));
          }
        }
      }
    };

    // --- Interactive Shuffle RTP & Wager Simulator ---
    const updateSimulator = () => {
      const rankSel = document.getElementById('simTargetRank');
      const rtpSel = document.getElementById('simRtpTier');
      const curInput = document.getElementById('simCurrentWager');
      if (!rankSel || !rtpSel || !curInput) return;

      const targetRank = Number(rankSel.value) || 1;
      const weight = Number(rtpSel.value) || 1;
      const myWeighted = Math.max(0, Number(curInput.value) || 0);
      const entries = collectEntries('shuffle');
      const target = entries.find((e) => e.rank === targetRank);
      const targetWager = target?.wager ?? 0;
      const targetPrize = target?.prize ?? 0;

      const weightedNeeded = Math.max(0, targetWager - myWeighted + (targetWager > 0 ? 0.01 : 1));
      const rawNeeded = weightedNeeded / weight;
      const roi = rawNeeded > 0 && targetPrize > 0 ? (targetPrize / rawNeeded) * 100 : 0;

      const setTxt = (id, v) => { const n = document.getElementById(id); if (n) n.textContent = v; };
      setTxt('simWeightedGap', fmtUsd(weightedNeeded));
      setTxt('simRawRequired', fmtUsd(rawNeeded));
      setTxt('simTargetReward', targetPrize > 0 ? `${fmtUsd(targetPrize)} (${roi.toFixed(2)}% back)` : '—');
    };

    ['simTargetRank', 'simRtpTier', 'simCurrentWager'].forEach((id) => {
      const el = document.getElementById(id);
      el?.addEventListener('input', updateSimulator);
      el?.addEventListener('change', updateSimulator);
    });

    // --- Find My Rank Search ---
    const runSearch = (scrollToMatch = false) => {
      const query = input.value.trim().toLowerCase();
      document.querySelectorAll('.is-match').forEach((el) => el.classList.remove('is-match'));
      if (!query) {
        gapBanner.hidden = true;
        gapBanner.textContent = '';
        return;
      }
      const entries = collectEntries(activeProvider());
      const rankQuery = query.startsWith('#')
        ? Number(query.slice(1))
        : /^\d+$/.test(query)
          ? Number(query)
          : null;
      const matches = entries.filter((e) => {
        if (rankQuery !== null && Number.isInteger(rankQuery)) return e.rank === rankQuery;
        return e.name && e.name.toLowerCase() !== 'open position' && e.name.toLowerCase().includes(query);
      });
      if (!matches.length) {
        gapBanner.hidden = false;
        gapBanner.textContent = `No active position matches "${input.value.trim()}".`;
        return;
      }
      matches.forEach((m) => m.el.classList.add('is-match'));
      const top = matches[0];
      if (scrollToMatch) top.el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      const above = entries.find((e) => e.rank === top.rank - 1 && e.wager !== null);

      gapBanner.hidden = false;
      gapBanner.textContent = '';
      const left = document.createElement('span');
      const strongName = document.createElement('strong');
      strongName.textContent = `#${top.rank} ${top.name}`;
      left.append(matches.length > 1 ? `Top match (${matches.length} found): ` : 'Matched ', strongName);
      if (top.wager !== null) left.append(` · ${fmtUsd(top.wager)} wagered`);

      const right = document.createElement('span');
      if (top.rank === 1 && top.wager !== null) {
        right.textContent = 'Currently leading the race';
      } else if (above && top.wager !== null) {
        const diff = above.wager - top.wager;
        const gap = diff > 0 ? diff : 0.01;
        const gapStrong = document.createElement('strong');
        gapStrong.textContent = fmtUsd(gap);
        right.append(gapStrong, ` behind #${above.rank}`);
        if (above.prize !== null && top.prize !== null && above.prize > top.prize) {
          right.append(` (+${fmtUsd(above.prize - top.prize)} reward tier)`);
        }
      } else if (top.wager === null) {
        right.textContent = 'Position currently open';
      }
      gapBanner.append(left, right);
    };

    input.addEventListener('input', () => runSearch(false));
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); runSearch(true); }
    });

    // --- Timezone Switcher ---
    const formatWindow = (pair, mode) => {
      if (!pair?.start || !pair?.end) return null;
      const opts = {
        month: 'short', day: 'numeric', year: 'numeric',
        hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
      };
      if (mode === 'et') opts.timeZone = 'America/New_York';
      const fmt = new Intl.DateTimeFormat('en-US', opts);
      return `${fmt.format(new Date(pair.start * 1000))} → ${fmt.format(new Date(pair.end * 1000))}`;
    };

    const toggleTimezone = () => {
      const next = tzBtn.dataset.tzMode === 'et' ? 'local' : 'et';
      tzBtn.dataset.tzMode = next;
      const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Local';
      tzBtn.textContent = next === 'et' ? 'Times: Eastern (ET)' : `Times: ${localZone}`;
      tzBtn.setAttribute('aria-pressed', String(next === 'local'));

      const sWin = formatWindow(windows.shuffle, next);
      const eWin = formatWindow(windows.empiredrop, next);
      if (document.getElementById('raceWindow') && sWin) document.getElementById('raceWindow').textContent = sWin;
      if (document.getElementById('empireRaceWindow') && eWin) document.getElementById('empireRaceWindow').textContent = eWin;
      const label = next === 'et' ? 'Eastern Time · USD' : `${localZone} · USD`;
      if (document.getElementById('shuffleRaceMode')) document.getElementById('shuffleRaceMode').textContent = label;
      if (document.getElementById('empireRaceMode')) document.getElementById('empireRaceMode').textContent = label;
      showToast(next === 'et' ? 'Showing Eastern Time (ET).' : `Showing local time (${localZone}).`);
    };
    tzBtn.addEventListener('click', toggleTimezone);

    // Sync on live updates
    const onShuffleUpdate = () => { decorateBoard('shuffle'); updateSimulator(); runSearch(false); updatePinnedTitle(); };
    const onEmpireUpdate = (event) => {
      const sched = event?.detail?.schedule;
      if (sched?.start_time && sched?.end_time) windows.empiredrop = { start: sched.start_time, end: sched.end_time };
      if (event?.detail?.shuffle_site?.start_time && event?.detail?.shuffle_site?.end_time) {
        windows.shuffle = { start: event.detail.shuffle_site.start_time, end: event.detail.shuffle_site.end_time };
      }
      decorateBoard('empiredrop');
      runSearch(false);
      updatePinnedTitle();
    };

    document.addEventListener('shuffle:update', onShuffleUpdate);
    document.addEventListener('empiredrop:update', onEmpireUpdate);
    document.getElementById('shuffleTab')?.addEventListener('click', () => setTimeout(() => { decorateBoard('shuffle'); runSearch(false); }, 0));
    document.getElementById('empireTab')?.addEventListener('click', () => setTimeout(() => { decorateBoard('empiredrop'); runSearch(false); }, 0));

    // Initial decoration
    decorateBoard('shuffle');
    decorateBoard('empiredrop');
    updateSimulator();
    updatePinnedTitle();

    // "/" quick search shortcut
    document.addEventListener('keydown', (e) => {
      if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '')) {
        e.preventDefault();
        input.focus();
      } else if (e.key === 'Escape' && document.activeElement === input) {
        input.value = '';
        runSearch(false);
        input.blur();
      }
    });

    publicStateApi = { focusSearch: () => input.focus(), toggleTimezone };
  };

  /* ---------- 7. History Page: Provider Switcher + Live Filter + CSV Export ---------- */
  const initHistorySuite = () => {
    const page = document.querySelector('.history-page');
    if (!page) return;

    const shBtn = document.getElementById('historyShuffleTab');
    const edBtn = document.getElementById('historyEmpireTab');
    const shSec = document.getElementById('historyShuffleSection');
    const edSec = document.getElementById('historyEmpireSection');

    if (shBtn && edBtn && shSec && edSec) {
      const setTab = (which) => {
        const isEd = which === 'empiredrop';
        shBtn.classList.toggle('active', !isEd);
        edBtn.classList.toggle('active', isEd);
        shBtn.setAttribute('aria-selected', String(!isEd));
        edBtn.setAttribute('aria-selected', String(isEd));
        shSec.hidden = isEd;
        edSec.hidden = !isEd;
      };
      shBtn.addEventListener('click', () => setTab('shuffle'));
      edBtn.addEventListener('click', () => setTab('empiredrop'));
    }

    const tbody = document.getElementById('historyRows');
    const heading = document.querySelector('.history-result-heading');
    if (!tbody || !heading) return;

    const tools = document.createElement('div');
    tools.className = 'utility-bar';
    const searchWrap = document.createElement('div');
    searchWrap.className = 'search-field';
    const filter = document.createElement('input');
    filter.type = 'search';
    filter.id = 'historyPlayerFilter';
    filter.placeholder = 'Filter historical standings...';
    filter.setAttribute('aria-label', 'Filter historical leaderboard rows');
    searchWrap.append(filter);

    const exportBtn = document.createElement('button');
    exportBtn.type = 'button';
    exportBtn.className = 'button small';
    exportBtn.id = 'historyExportCsv';
    exportBtn.textContent = 'Export CSV';
    tools.append(searchWrap, exportBtn);
    heading.after(tools);

    filter.addEventListener('input', () => {
      const q = filter.value.trim().toLowerCase();
      tbody.querySelectorAll('tr').forEach((tr) => {
        if (tr.querySelector('.empty')) return;
        tr.hidden = Boolean(q && !tr.textContent.toLowerCase().includes(q));
      });
    });

    exportBtn.addEventListener('click', () => {
      const weekId = page.dataset.selectedWeek || 'race-history';
      const rows = [['Place', 'Player', 'Weighted Wager (USD)', 'Place Reward (USD)']];
      tbody.querySelectorAll('tr').forEach((tr) => {
        const cells = [...tr.querySelectorAll('td')];
        if (cells.length === 4) {
          rows.push(cells.map((td) => `"${td.textContent.trim().replace(/"/g, '""')}"`));
        }
      });
      const csv = rows.map((r) => r.join(',')).join('
') + '
';
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `redhunllef-${weekId}.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  };

  /* ---------- 8. Command Palette (Cmd+K / Ctrl+K) ---------- */
  const initCommandPalette = () => {
    const backdrop = document.createElement('div');
    backdrop.className = 'cmdk-backdrop';
    backdrop.id = 'cmdkBackdrop';
    backdrop.hidden = true;
    backdrop.setAttribute('role', 'dialog');
    backdrop.setAttribute('aria-modal', 'true');
    backdrop.setAttribute('aria-label', 'Quick command palette');

    const dialog = document.createElement('div');
    dialog.className = 'cmdk-dialog';

    const header = document.createElement('div');
    header.className = 'cmdk-header';
    const input = document.createElement('input');
    input.type = 'search';
    input.placeholder = 'Type a command or jump to...';
    input.setAttribute('aria-label', 'Command search');
    header.append(input);

    const list = document.createElement('div');
    list.className = 'cmdk-list';

    const foot = document.createElement('div');
    foot.className = 'cmdk-foot';
    foot.innerHTML = '<span>↑↓ Navigate · Enter Run</span><span>Esc Close</span>';

    dialog.append(header, list, foot);
    backdrop.append(dialog);
    document.body.append(backdrop);

    const commands = [
      { label: 'Switch to Shuffle Leaderboard', hint: 'Top 15', run: () => { if (document.getElementById('shuffleTab')) { document.getElementById('shuffleTab').click(); document.getElementById('leaderboard')?.scrollIntoView({ behavior: 'smooth' }); } else { location.assign('/#leaderboard'); } } },
      { label: 'Switch to EmpireDrop Leaderboard', hint: 'Code Red', run: () => { if (document.getElementById('empireTab')) { document.getElementById('empireTab').click(); document.getElementById('leaderboard')?.scrollIntoView({ behavior: 'smooth' }); } else { location.assign('/?provider=empiredrop#leaderboard'); } } },
      { label: 'Find My Rank / Gap Calculator', hint: 'Shortcut /', run: () => { if (publicStateApi) publicStateApi.focusSearch(); else location.assign('/#leaderboard'); } },
      { label: 'Jump to RTP & Wager Simulator', hint: 'Shuffle', run: () => { document.getElementById('shuffleTab')?.click(); document.getElementById('shuffleSimulator')?.scrollIntoView({ behavior: 'smooth' }); } },
      { label: 'Copy Affiliate Code "Red"', hint: 'Clipboard', run: async () => { try { await navigator.clipboard.writeText('Red'); showToast('Code "Red" copied.'); } catch { showToast('Affiliate code: Red'); } } },
      { label: 'Toggle Timezone (Eastern ↔ Local)', hint: 'Schedule', run: () => { if (publicStateApi) publicStateApi.toggleTimezone(); else showToast('Open the leaderboard page to switch timezones.'); } },
      { label: 'Cycle Visual Theme (Obsidian / OLED / Light)', hint: 'Appearance', run: cycleTheme },
      { label: 'Open Race History & Hall of Fame', hint: '/history', run: () => location.assign('/history') },
      { label: 'Open Admin Control Plane', hint: '/admin', run: () => location.assign('/admin') },
    ];

    let activeIdx = 0;
    let filtered = commands;

    const renderList = () => {
      const q = input.value.trim().toLowerCase();
      filtered = q ? commands.filter((c) => (c.label + ' ' + c.hint).toLowerCase().includes(q)) : commands;
      if (activeIdx >= filtered.length) activeIdx = 0;
      list.replaceChildren(...filtered.map((cmd, idx) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'cmdk-item';
        btn.setAttribute('aria-selected', String(idx === activeIdx));
        const span = document.createElement('span');
        span.textContent = cmd.label;
        const small = document.createElement('small');
        small.textContent = cmd.hint;
        btn.append(span, small);
        btn.addEventListener('click', () => { close(); cmd.run(); });
        return btn;
      }));
    };

    const open = () => {
      backdrop.hidden = false;
      input.value = '';
      activeIdx = 0;
      renderList();
      input.focus();
    };
    const close = () => { backdrop.hidden = true; };

    document.getElementById('cmdkTrigger')?.addEventListener('click', open);
    backdrop.addEventListener('click', (e) => { if (e.target === backdrop) close(); });
    input.addEventListener('input', () => { activeIdx = 0; renderList(); });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { e.preventDefault(); close(); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); activeIdx = (activeIdx + 1) % Math.max(1, filtered.length); renderList(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); activeIdx = (activeIdx - 1 + Math.max(1, filtered.length)) % Math.max(1, filtered.length); renderList(); }
      else if (e.key === 'Enter' && filtered[activeIdx]) { e.preventDefault(); const fn = filtered[activeIdx].run; close(); fn(); }
    });

    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (backdrop.hidden) open();
        else close();
      }
    });
  };

  initHeaderTools();
  initKickBar();
  initPublicSuite();
  initHistorySuite();
  initCommandPalette();
})();
