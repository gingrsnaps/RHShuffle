/* RedHunllef v4 Admin Quality-of-Life Enhancements
   - Show/Hide password toggle on Sign-in
   - 1-Click Prize Pool Presets for Shuffle (Top 15) & EmpireDrop (Top 10)
   - 1-Click Copy Discord Winners Recap for Shuffle & EmpireDrop */
(() => {
  'use strict';

  const toast = (msg) => {
    const node = document.getElementById('toast');
    if (!node) return;
    node.textContent = msg;
    node.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { node.hidden = true; }, 3500);
  };

  /* ---------- 1. Show/Hide Password Toggle ---------- */
  document.querySelectorAll('[data-pw-toggle]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = document.getElementById(btn.dataset.pwToggle);
      if (!target) return;
      const show = target.type === 'password';
      target.type = show ? 'text' : 'password';
      btn.textContent = show ? 'Hide' : 'Show';
      btn.setAttribute('aria-pressed', String(show));
    });
  });

  /* ---------- 2. Shuffle Top-15 Prize Presets ---------- */
  const SHUFFLE_PRESETS = {
    standard5000: [1800, 1200, 800, 450, 200, 150, 90, 80, 70, 60, 20, 20, 20, 20, 20],
    compact2500:  [1000, 600, 350, 200, 100, 75, 50, 35, 25, 15, 10, 10, 10, 10, 10],
    major10000:   [4000, 2250, 1250, 750, 500, 350, 250, 200, 150, 100, 40, 40, 40, 40, 40],
    clear:        [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  };

  document.querySelectorAll('[data-shuffle-preset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const values = SHUFFLE_PRESETS[btn.dataset.shufflePreset];
      if (!values) return;
      values.forEach((amount, idx) => {
        const input = document.getElementById('f-prize_' + (idx + 1));
        if (input) input.value = String(amount);
      });
      document.getElementById('f-prize_1')?.dispatchEvent(new Event('input', { bubbles: true }));
      toast('Shuffle prize preset applied to draft. Review & save to publish.');
    });
  });

  /* ---------- 3. EmpireDrop Top-10 Split Presets ---------- */
  const EMPIRE_PRESETS = {
    standard2000: { pool: '2000.00', rewards: [1000, 450, 200, 125, 75, 50, 25, 25, 25, 25] },
    standard1000: { pool: '1000.00', rewards: [350, 225, 150, 90, 65, 40, 25, 20, 20, 15] },
    even2000:     { pool: '2000.00', rewards: [200, 200, 200, 200, 200, 200, 200, 200, 200, 200] },
    clear:        { pool: '', rewards: ['', '', '', '', '', '', '', '', '', ''] },
  };

  document.querySelectorAll('[data-empire-preset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const preset = EMPIRE_PRESETS[btn.dataset.empirePreset];
      if (!preset) return;
      const poolEl = document.getElementById('empirePrizePool');
      if (poolEl && preset.pool !== '') poolEl.value = preset.pool;
      preset.rewards.forEach((val, idx) => {
        const field = document.getElementById('empireReward' + (idx + 1));
        if (field) field.value = val === '' ? '' : Number(val).toFixed(2);
      });
      poolEl?.dispatchEvent(new Event('input', { bubbles: true }));
      toast('EmpireDrop reward split filled in draft. Validate draft before publishing.');
    });
  });

  /* ---------- 4. 1-Click Copy Discord Winners Recap ---------- */
  document.querySelectorAll('[data-copy-discord]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const kind = btn.dataset.copyDiscord;
      const lines = [];
      if (kind === 'shuffle') {
        const win = document.querySelector('[data-provider-summary="shuffle-window"]')?.textContent || '';
        lines.push('**RedHunllef Shuffle Wager Race · Top 15**');
        if (win) lines.push(`Window: ${win}`);
        lines.push('');
        document.querySelectorAll('#participantsBody tr[data-player]').forEach((tr) => {
          const cells = tr.querySelectorAll('td');
          const rank = cells[0]?.textContent?.trim();
          const name = tr.dataset.player;
          const wager = cells[2]?.textContent?.trim();
          if (rank && name) lines.push(`**#${rank}** \`${name}\` — **${wager}**`);
        });
      } else {
        const win = document.getElementById('empireSavedWindow')?.textContent || '';
        const pool = document.getElementById('empirePublishedPool')?.textContent || '';
        lines.push('**RedHunllef EmpireDrop Race · Code Red**');
        if (pool) lines.push(`Prize Pool: **${pool}**`);
        if (win) lines.push(`Window: ${win}`);
        lines.push('');
        document.querySelectorAll('#empireAdminRows tr').forEach((tr) => {
          const name = tr.querySelector('.empire-player-name')?.textContent?.trim();
          if (!name) return;
          const cells = tr.querySelectorAll('td');
          const rank = cells[0]?.textContent?.trim();
          const wager = cells[2]?.textContent?.trim();
          lines.push(`**#${rank}** \`${name}\` — **${wager}**`);
        });
      }
      if (lines.length <= 3) {
        toast('No confirmed players available to copy yet.');
        return;
      }
      try {
        await navigator.clipboard.writeText(lines.join('\n'));
        toast('Discord formatted standings copied to clipboard.');
      } catch {
        toast('Clipboard unavailable in this browser.');
      }
    });
  });
})();
