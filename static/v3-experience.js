/* RedHunllef v3 Final Public Experience
   100% CSP-compliant, lightweight, zero clutter. */
(() => {
  'use strict';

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

  /* ---------- 3. Muted Styling for Unannounced Place Rewards ---------- */
  const initLeaderboardPolish = () => {
    if (!document.getElementById('leaderboard')) return;

    const styleRewards = () => {
      document.querySelectorAll('#shuffleBoard [data-prize], #empireBoard [data-empire-prize], #empireBoard [data-empire-row-prize]').forEach((node) => {
        node.classList.toggle('is-unannounced', node.textContent?.trim() === '—');
      });
    };

    document.addEventListener('public:sync', styleRewards);
    document.addEventListener('shuffle:update', styleRewards);
    document.addEventListener('empiredrop:update', styleRewards);
    document.getElementById('shuffleTab')?.addEventListener('click', () => setTimeout(styleRewards, 0));
    document.getElementById('empireTab')?.addEventListener('click', () => setTimeout(styleRewards, 0));
    styleRewards();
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
