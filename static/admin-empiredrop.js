/* Protected EmpireDrop-only admin panel. No raw keys are transmitted to the browser. */
(() => {
  'use strict';
  if (!document.getElementById('empireAdminTitle')) return;
  const id = x => document.getElementById(x);
  let pending = false, expired = false;
  const mode = id('empireMode');
  const start = id('empireStart');
  const end = id('empireEnd');
  const preview = id('empireSchedulePreview');
  function updateSchedulePreview() {
    if (!mode) return;
    const custom = mode.value === 'custom';
    if (start) start.required = custom;
    if (end) end.required = custom;
    if (preview) preview.textContent = custom
      ? `Will save EmpireDrop: ${(start?.value || 'start required').replace('T', ' ')} Eastern → ${(end?.value || 'end required').replace('T', ' ')} Eastern`
      : 'Monthly mode selected: every 28th at 6 PM Eastern. Custom date fields are ignored.';
  }
  // Editing either date must activate custom mode. The old interface could
  // silently accept Weekly while ignoring both newly entered values.
  for (const field of [start, end]) {
    for (const event of ['input', 'change']) field?.addEventListener(event, () => {
      if (mode) mode.value = 'custom';
      updateSchedulePreview();
    });
  }
  mode?.addEventListener('change', updateSchedulePreview);
  id('empireResetMonthly')?.addEventListener('click', () => {
    if (mode) { mode.value='monthly'; mode.dispatchEvent(new Event('change',{bubbles:true})); }
    updateSchedulePreview();
  });
  updateSchedulePreview();
  const fmt = t => t ? new Intl.DateTimeFormat('en-US', {timeZone:'America/New_York', dateStyle:'medium', timeStyle:'short'}).format(new Date(t*1000)) + ' ET' : 'Not yet verified';
  const render = data => {
    if (expired) return;
    if (data.schedule) {
      // The saved admin display and the public race clock use one schedule.
      // Never overwrite unsaved values inside the active date form.
      if (id('empireSavedWindow')) id('empireSavedWindow').textContent =
        (data.schedule.start_et || '') + ' → ' + (data.schedule.end_et || '');
      if (id('empireSavedMode')) id('empireSavedMode').textContent =
        data.schedule.mode === 'monthly' ? 'Monthly · 28th to 28th, 6 PM Eastern' : 'Custom race dates';
    }
    id('empireAdminStatus').textContent = data.label || 'Awaiting verified EmpireDrop data';
    id('empireAdminConfirmed').textContent = fmt(data.updated_at);
    id('empireAdminAttempted').textContent = fmt(data.attempt_at);
    id('empireAdminChecking').textContent = data.checking ? 'Checking provider' : data.queued_at > data.attempt_at ? 'Refresh queued' : 'Idle';
    id('empireError').hidden = !data.error;
    id('empireError').textContent = data.error || '';
    const provider = data.provider_race || {};
    if (id('empireSourceMode')) id('empireSourceMode').textContent =
      provider.source_mode === 'legacy_date_range' ? 'Legacy affiliate date-range feed' :
      provider.source_mode === 'partner_race' ? 'Modern partner race' : 'Awaiting first connection';
    if (id('empireCurrencyNote')) id('empireCurrencyNote').textContent = data.fx_note || 'USD totals pending validation';
    if (id('empireOfficialSlug')) id('empireOfficialSlug').textContent = provider.race_slug || data.configuration?.race_slug || 'Auto-discovery';
    if (id('empireOfficialWindow')) id('empireOfficialWindow').textContent = provider.provider_start_et ? provider.provider_start_et + ' → ' + provider.provider_end_et : 'No matched provider race yet';
    if (id('empireCacheDuration')) id('empireCacheDuration').textContent = String(provider.cache_duration || data.effective_interval || 90) + ' seconds';
    const body = document.createDocumentFragment();
    (Array.isArray(data.rows) ? data.rows.slice(0,15) : []).forEach(r => {
      const tr = document.createElement('tr');
      for (const v of [String(r.source_rank || r.rank).padStart(2,'0'), r.username, r.wager]) {
        const td = document.createElement('td'); td.textContent = String(v ?? ''); tr.appendChild(td);
      }
      body.appendChild(tr);
    });
    if (!body.childNodes.length) {
      const tr = document.createElement('tr'); const td = document.createElement('td'); td.colSpan = 3;
      td.textContent = 'No verified EmpireDrop wagers for the selected period.'; tr.appendChild(td); body.appendChild(tr);
    }
    id('empireAdminRows').replaceChildren(body);
  };
  const clear = () => {
    expired = true; id('empireAdminRows').replaceChildren();
    id('empireAdminStatus').textContent = 'Admin session expired. Sign in again.';
    id('empireAdminConfirmed').textContent = 'Private data hidden';
    id('empireAdminAttempted').textContent = 'Private data hidden';
  };
  async function poll() {
    if (pending || document.hidden || expired) return;
    pending = true;
    try {
      const response = await fetch('/admin/empiredrop/status', {credentials:'same-origin', cache:'no-store'});
      if (response.status === 401 || response.status === 403) { clear(); return; }
      if (!response.ok) throw new Error('Status unavailable');
      render(await response.json());
    } catch { if (!expired) id('empireAdminStatus').textContent = 'Status request failed; last known results may be stale.'; }
    finally { pending = false; }
  }
  const discover = id('empireDiscoverRaces');
  discover?.addEventListener('click', async () => {
    discover.disabled = true;
    const out=id('empireRacesResult'),picker=id('empireRacePicker'),wrap=id('empireRacePickerWrap');
    if(out)out.textContent='Retrieving running EmpireDrop races…';
    try {
      const response=await fetch('/admin/empiredrop/races', {method:'POST',credentials:'same-origin',cache:'no-store',
        headers:{'X-CSRF-Token':discover.dataset.csrf,'Accept':'application/json'}});
      const body=await response.json();
      if(!response.ok)throw Error(body.message||'Provider discovery unsuccessful');
      if(picker) {
        picker.replaceChildren(new Option('Select a running race',''));
        for(const item of (body.races||[])) {
          const label=String(item.name||item.slug)+' · '+String(item.currency||'')+' · '+String(item.start_date||'').slice(0,10);
          picker.add(new Option(label,item.slug));
        }
      }
      if(wrap)wrap.hidden=!body.races?.length;
      if(out)out.textContent=(body.races?.length||0)+' running races found. Choose a race to fill the slug, then save.';
    } catch(error){if(out)out.textContent=String(error?.message||'Could not list races').slice(0,220);}
    finally{discover.disabled=false;}
  });
  id('empireRacePicker')?.addEventListener('change',event=>{
    const slug=id('empire-race-slug');
    if(slug){slug.value=event.target.value;slug.dispatchEvent(new Event('input',{bubbles:true}));}
  });
  const test = id('testEmpireConnection');
  if (test) test.addEventListener('click', async () => {
    test.disabled = true;
    id('empireTestResult').textContent = 'Testing official EmpireDrop connection without saving any wagers…';
    try {
      const response = await fetch('/admin/empiredrop/test', {
        method:'POST', credentials:'same-origin', cache:'no-store',
        headers:{'X-CSRF-Token':test.dataset.csrf, 'Accept':'application/json'}
      });
      if (response.status === 401 || response.status === 403) { clear(); return; }
      const value = await response.json();
      id('empireTestResult').textContent = (value.ok ? 'Confirmed: ' : 'Not connected: ') + (value.message || 'No result');
    } catch { id('empireTestResult').textContent = 'Unable to complete the test.'; }
    finally { test.disabled = false; }
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  window.setInterval(poll, 15000);
  poll();
})();
