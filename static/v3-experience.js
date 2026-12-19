/* RedHunllef v3 Refined Public Experience
   100% CSP-compliant, lightweight, zero clutter. */
(() => {
  'use strict';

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
    showToast._t = setTimeout(() => { node.hidden = true; }, 2800);
  };

  /* ---------- 1. Subtle Click-to-Copy on "Use code RED" Pill ---------- */
  document.addEventListener('click', async (event) => {
    const btn = event.target.closest('[data-copy-code]');
    if (!btn) return;
    const code = btn.dataset.copyCode || 'Red';
    try {
      await navigator.clipboard.writeText(code);
      showToast(`Code "${code}" copied.`);
    } catch {
      showToast(`Affiliate code: ${code}`);
    }
  });

  /* ---------- 2. Kick Live Broadcast Theater Bar ---------- */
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
    document.addEventListener('public:sync', (e) => {
      renderStream(e.detail?.stream, e.detail?.site);
    });
  };

  /* ---------- 3. Clean Podium Lead/Gap Text & Unannounced Reward Polish ---------- */
  const initLeaderboardPolish = () => {
    if (!document.getElementById('leaderboard')) return;

    const collectEntries = (provider) => {
      const entries = [];
      if (provider === 'shuffle') {
        document.querySelectorAll('#shuffleBoard [data-rank]').forEach((el) => {
          const rank = Number(el.dataset.rank);
          const wagerStr = el.querySelector('[data-wager]')?.textContent?.trim() || '—';
          const prizeNode = el.querySelector('[data-prize]');
          const prizeStr = prizeNode?.textContent?.trim() || '—';
          entries.push({ rank, wager: parseUsd(wagerStr), prizeStr, el, prizeNode });
        });
      } else {
        document.querySelectorAll('#empireBoard [data-empire-position]').forEach((el) => {
          const rank = Number(el.dataset.empirePosition);
          const wagerStr = (
            el.querySelector(`[data-empire-wager="${rank}"]`) ||
            el.querySelector(`[data-empire-row-wager="${rank}"]`)
          )?.textContent?.trim() || '—';
          const prizeNode =
            el.querySelector(`[data-empire-prize="${rank}"]`) ||
            el.querySelector(`[data-empire-row-prize="${rank}"]`);
          const prizeStr = prizeNode?.textContent?.trim() || '—';
          entries.push({ rank, wager: parseUsd(wagerStr), prizeStr, el, prizeNode });
        });
      }
      return entries.sort((a, b) => a.rank - b.rank);
    };

    const decorateBoard = (provider) => {
      const entries = collectEntries(provider);
      const leader = entries.find((e) => e.rank === 1 && e.wager !== null);
      const runnerUp = entries.find((e) => e.rank === 2 && e.wager !== null);

      for (const entry of entries) {
        if (entry.prizeNode) {
          entry.prizeNode.classList.toggle('is-unannounced', entry.prizeStr === '—');
        }
        if (entry.el.classList.contains('podium-card')) {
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
      }
    };

    const refreshAll = () => {
      decorateBoard('shuffle');
      decorateBoard('empiredrop');
    };

    document.addEventListener('public:sync', refreshAll);
    document.addEventListener('shuffle:update', () => decorateBoard('shuffle'));
    document.addEventListener('empiredrop:update', () => decorateBoard('empiredrop'));
    document.getElementById('shuffleTab')?.addEventListener('click', () => setTimeout(() => decorateBoard('shuffle'), 0));
    document.getElementById('empireTab')?.addEventListener('click', () => setTimeout(() => decorateBoard('empiredrop'), 0));
    refreshAll();
  };

  /* ---------- 4. History Page: Clean Shuffle / EmpireDrop Archive Switcher ---------- */
  const initHistoryTabs = () => {
    const shBtn = document.getElementById('historyShuffleTab');
    const edBtn = document.getElementById('historyEmpireTab');
    const shSec = document.getElementById('historyShuffleSection');
    const edSec = document.getElementById('historyEmpireSection');
    if (!shBtn || !edBtn || !shSec || !edSec) return;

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
  };

  initKickBar();
  initLeaderboardPolish();
  initHistoryTabs();
})();
