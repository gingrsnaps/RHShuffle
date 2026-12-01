/* Actual Chromium + isolated Flask routes. No production store or provider keys. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const playwright = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES
  ? require(path.join(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES, 'playwright')) : require('playwright');
const base = process.env.UI_FIXTURE_URL || 'http://127.0.0.1:8091';
const output = process.env.UI_SCREENSHOTS || path.resolve(__dirname, '../../ui-checks');
fs.mkdirSync(output, {recursive: true});
(async () => {
  const launchOptions = {headless: true};
  if (process.env.UI_CHROMIUM_MODULE) {
    const {default: chromium} = await import(process.env.UI_CHROMIUM_MODULE);
    launchOptions.executablePath = await chromium.executablePath(); launchOptions.args = chromium.args;
  } else if (process.env.UI_CHROME_PATH) launchOptions.executablePath = process.env.UI_CHROME_PATH;
  const browser = await playwright.chromium.launch(launchOptions);
  const context = await browser.newContext({viewport: {width: 1440, height: 1050}, reducedMotion: 'reduce'});
  const page = await context.newPage();
  const errors = []; let publicRequests = 0, navigations = 0, checks = 0;
  page.on('request', request => { if (new URL(request.url()).pathname === '/public-state') publicRequests++; });
  page.on('pageerror', error => errors.push(error.message));
  page.on('framenavigated', frame => { if (frame === page.mainFrame()) navigations++; });
  page.on('dialog', dialog => dialog.accept());
  const check = (condition, message) => { assert.ok(condition, message); checks++; };
  const text = selector => page.locator(selector).textContent();
  async function noOverflow(label) {
    const widths = await page.evaluate(() => ({actual: document.documentElement.scrollWidth, viewport: innerWidth}));
    check(widths.actual <= widths.viewport + 1, `${label}: body overflow ${widths.actual}/${widths.viewport}`);
  }
  async function screenshot(name) {
    // Full-page captures must start at the top so sticky navigation and the
    // off-screen keyboard skip link are not painted midway through the image.
    await page.evaluate(() => { document.activeElement?.blur(); window.scrollTo({top:0,behavior:'instant'}); });
    await page.screenshot({path:path.join(output,name),fullPage:true});
  }
  async function validate() {
    const response = page.waitForResponse(r => new URL(r.url()).pathname === '/admin/empiredrop/preview');
    await page.locator('#testEmpireConnection').click(); const result = await response;
    await page.waitForFunction(() => !document.getElementById('empireDraftForm').hasAttribute('aria-busy'));
    return result.json();
  }
  async function publish() {
    const response = page.waitForResponse(r => new URL(r.url()).pathname === '/admin/empiredrop/publish');
    await page.locator('#empirePublish').click(); const result = await response;
    await page.waitForFunction(() => !document.getElementById('empireDraftForm').hasAttribute('aria-busy'));
    const body = await result.json(); check(result.ok() && body.ok, 'Atomic publication accepted: ' + JSON.stringify(body.error));
    return body;
  }
  async function openTools() { await page.locator('#empireDraftTools').evaluate(node => { node.open = true; }); }
  async function loadPublished() {
    await openTools(); await page.locator('#empireReloadPublished').click();
    await page.waitForFunction(() => document.getElementById('empireDraftStatus').textContent.includes('Published settings loaded'));
  }
  try {
    if (process.env.UI_HISTORY_ONLY === '1') {
      await page.goto(base+'/admin',{waitUntil:'networkidle'});
      await page.locator('#username').fill('gingrsnaps'); await page.locator('#password').fill('browser-fixture-password');
      await page.getByRole('button',{name:/^Sign in/}).click(); await page.locator('.admin-main h1').waitFor();
      await page.route('**/admin/empiredrop/status',async route=>{
        const response=await route.fetch(),state=await response.json();
        const usd={provider_name:'Verified USD fixture',currency:'USD',source_mode:'selected_race',status:'last_confirmed',updated_at:1796068800,rows:[{rank:1,username:'Fixture player',wager:'$100.00'}]};
        state.history=[usd,{...usd,provider_name:'Legacy EUR fixture',currency:'EUR',source_mode:'legacy_date_range',rows:[{rank:1,username:'Fixture player',wager:'€75.00'}]},
          {...usd,provider_name:'Unknown currency fixture',currency:undefined},
          {...usd,provider_name:'Inconsistent legacy fixture',rows:[{rank:1,username:'Fixture player',wager:'€50.00'}]}];
        await route.fulfill({response,json:state});
      });
      await page.goto(base+'/admin?tab=empiredrop',{waitUntil:'networkidle'});
      await page.waitForFunction(()=>document.querySelectorAll('#empireHistoryList .archived-race').length===4);
      const headers=await page.locator('#empireHistoryList thead th:last-child').allTextContents();
      check(headers[0]==='Wager total (USD)','Verified modern USD history keeps its USD label');
      check(headers[1]==='Wager total','Legacy EUR history uses a neutral label');
      check(headers[2]==='Wager total','Unknown history currency uses a neutral label');
      check(headers[3]==='Wager total','Conflicting amount notation cannot be labeled USD');
      check((await text('#empireHistoryList')).includes('€75.00'),'Archived original currency amounts are preserved');
      check(errors.length===0,'History rendering has no browser runtime errors');
      console.log(JSON.stringify({ok:true,checks,browser:'Chromium',scope:'archive currency labels'}));
      return;
    }
    await page.goto(base, {waitUntil: 'networkidle'});
    check(await text('#raceTitle') === 'RedHunllef Wager Race', 'Shuffle title');
    check(await page.locator('#shuffleTab').getAttribute('aria-selected') === 'true', 'Default provider remains Shuffle');
    check((await text('[data-rank="1"] [data-wager]')).startsWith('$'), 'Shuffle totals are USD');
    await page.goto(base + '/?provider=empiredrop#leaderboard', {waitUntil: 'networkidle'});
    const serverHTML = await (await context.request.get(base+'/?provider=empiredrop')).text();
    check(/id="empirePrizeAmount"[^>]*>\s*\$2,000\.00/.test(serverHTML), 'Server HTML includes the announced $2,000 pool');
    check(await text('#empirePrizeAmount') === '$2,000.00', 'Public current-race pool is exactly $2,000.00');
    check(await page.locator('#empireSourceLink').count() === 1, 'One official payout-details link');
    check(await text('[data-empire-prize="1"]') === '—', 'Default announcement does not invent place rewards');
    check(await page.locator('#empireTab').getAttribute('aria-selected') === 'true', 'Direct public link selects EmpireDrop');
    check(await text('#raceTitle') === 'RedHunllef Wager Race', 'Empire exact title');
    check(await page.locator('#empireRaceClock').isVisible(), 'Empire countdown visible');
    check(!(await page.locator('#shuffleRaceClock').isVisible()), 'Only selected race clock visible');
    check(await page.locator('[data-empire-position]').count() === 10, 'Verified capacity produces 10 slots');
    const names = await page.locator('[data-empire-name],[data-empire-row-name]').allTextContents();
    check(names.filter(name => name !== 'Open position').length === 8, 'Eight verified participants');
    check(names.filter(name => name === 'Open position').length === 2, 'Only two open positions');
    check(await page.locator('[data-empire-position="11"]').count() === 0, 'No invented eleventh position');
    await page.evaluate(() => { const boot=JSON.parse(document.body.dataset.bootstrap); document.dispatchEvent(new CustomEvent('empiredrop:update',{detail:{...boot.empiredrop,rows_limit:20}})); });
    check(await page.locator('[data-empire-position]').count() === 20, 'A different verified capacity updates all public slots');
    await page.evaluate(() => { const boot=JSON.parse(document.body.dataset.bootstrap); document.dispatchEvent(new CustomEvent('empiredrop:update',{detail:boot.empiredrop})); });
    check(await page.locator('[data-empire-position]').count() === 10, 'Restored capacity removes obsolete slots');
    check((await text('#empireDescription')).includes('custom'), 'Custom period description');
    check((await text('#empireProviderCache')).includes('300 seconds'), 'Actual provider cache is disclosed');
    check((await page.locator('#empireSourceLink').getAttribute('href')).endsWith('/2000-code-red-leaderboard-7582tql1zt'), 'Exact official race link');
    const clock = await text('#empireCountdown'), beforeTick = publicRequests;
    check(/^\d+d \d{2}h \d{2}m \d{2}s$/.test(clock), 'Countdown includes seconds');
    await page.waitForTimeout(1150);
    check(await text('#empireCountdown') !== clock, 'One-second clock advances locally');
    check(publicRequests === beforeTick, 'Clock does not poll the provider');
    await noOverflow('Public desktop');
    await screenshot('public-empire-desktop.png');
    await page.route('**/public-state*', route => route.abort());
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await page.locator('#networkError').waitFor({state:'visible'});
    check(await page.locator('#empireBoard').isVisible(), 'Connection failure notice visible on Empire tab');
    await page.unroute('**/public-state*');
    await page.locator('#empireTab').press('ArrowLeft');
    check(await page.locator('#shuffleTab').getAttribute('aria-selected') === 'true', 'Keyboard provider selection');
    await page.locator('#shuffleTab').press('ArrowRight');
    check(await text('#empirePrizeAmount') === '$2,000.00', 'Empire pool remains correct after provider-tab switches');

    await page.goto(base + '/admin', {waitUntil: 'networkidle'});
    await page.locator('#username').fill('gingrsnaps'); await page.locator('#password').fill('browser-fixture-password');
    await page.getByRole('button', {name:/^Sign in/}).click(); await page.locator('.admin-main h1').waitFor();
    for (const tab of ['overview', 'shuffle', 'empiredrop', 'race', 'players', 'settings']) {
      await page.goto(base + '/admin?tab=' + tab, {waitUntil: 'networkidle'});
      check(await page.locator('.tabs a[aria-current="page"]').count() === 1, `${tab}: one selected navigation item`);
      await noOverflow(`Admin ${tab} desktop`);
    }
    // Actual polling must refresh the prominent summaries, not just diagnostics.
    await page.route('**/admin/status*', async route => {
      const response = await route.fetch(), data = await response.json();
      data.count = 23; data.jobs.shuffle.error = 'Fixture connection changed'; data.jobs.shuffle.last_success = 1796068800;
      data.site.start_et = 'Live summary start'; data.site.end_et = 'Live summary end';
      data.empiredrop.rows = data.empiredrop.rows.slice(0, 6); data.empiredrop.label = 'Fixture Empire status';
      await route.fulfill({response, json:data});
    });
    await page.goto(base + '/admin?tab=shuffle', {waitUntil:'networkidle'});
    check(await text('[data-provider-summary="shuffle-count"]') === '23', 'Shuffle count updates from status feed');
    check(await text('[data-provider-summary="shuffle-error"]') === 'Fixture connection changed', 'Shuffle main error updates from status feed');
    check((await text('[data-provider-summary="shuffle-window"]')).includes('Live summary'), 'Shuffle published dates update');
    await page.goto(base + '/admin?tab=overview', {waitUntil:'networkidle'});
    check(await text('[data-provider-summary="empire-count"]') === '6', 'Overview Empire count updates');
    check(await text('[data-provider-summary="empire-status"]') === 'Fixture Empire status', 'Overview Empire status updates');
    check(await text('[data-provider-summary="shuffle-count"]') === '23', 'Overview Shuffle count updates');
    await page.unroute('**/admin/status*');

    await page.goto(base + '/admin?tab=empiredrop', {waitUntil:'networkidle'});
    check(await page.locator('#empireMode').inputValue() === 'custom', 'Current verified race uses custom period');
    check(await page.locator('#empireStart').inputValue() === '2026-11-30T15:00', 'Current start is 3 PM Eastern');
    check(await page.locator('#empireEnd').inputValue() === '2026-12-30T19:00', 'Exclusive end is 7 PM Eastern');
    check(await page.locator('#empirePublish').isDisabled(), 'Unvalidated draft cannot publish');
    check(!(await page.locator('#empireCredentials').evaluate(node => node.open)), 'Credentials secondary and collapsed');
    check(await page.locator('#empireAdminRows tr').count() === 8, 'Private standings show real eight players');
    check(await text('#empirePublishedPool') === '$2,000.00', 'Published admin summary includes announced pool');
    check(await page.locator('#empirePrizePool').inputValue() === '2000.00', 'Combined draft loads the current pool');
    check(await page.locator('[data-empire-reward]').count() === 10, 'Admin exposes all ten place rewards');
    check((await page.locator('[data-empire-reward]').evaluateAll(nodes=>nodes.every(node=>node.value===''))), 'Initial place rewards are unset');
    const editorBox = await page.locator('#empireDatesTitle').boundingBox();
    check(editorBox.y < 450, 'Desktop editor starts above the fold');
    check(await page.locator('#empireRaceLink').evaluate(node=>node.tagName==='TEXTAREA'&&node.scrollWidth<=node.clientWidth+1), 'Full race link wraps instead of clipping');
    await screenshot('admin-empire-desktop.png');
    const publishedWindow = await text('#empireSavedWindow');
    const publicPage = await context.newPage();
    publicPage.on('pageerror', error => errors.push(error.message));
    await publicPage.goto(base+'/?provider=empiredrop#leaderboard',{waitUntil:'networkidle'});
    // Prize-only edits follow the same preview/publication gate and persist to disk.
    await page.locator('#empirePrizePool').fill('2500.00');
    const poolPreview = await validate();
    check(poolPreview.prize_pool.formatted === '$2,500.00', 'Preview uses the draft pool');
    check(await text('#empirePreviewPool') === '$2,500.00', 'Review card displays the draft pool');
    let publicState = await (await context.request.get(base+'/public-state')).json();
    check(publicState.empiredrop.prize_pool.formatted === '$2,000.00', 'Preview never changes the published pool');
    await publish();
    check(await text('#empirePublishedPool') === '$2,500.00', 'Pool publishes atomically and updates inline');
    await publicPage.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await publicPage.waitForFunction(() => document.getElementById('empirePrizeAmount').textContent === '$2,500.00');
    check(await publicPage.locator('#empirePrizeAmount').textContent() === '$2,500.00', 'An open public page updates the pool without navigation');
    const restarted = await (await context.request.get(base+'/_fixture/restarted-public')).json();
    check(restarted.prize_pool.formatted === '$2,500.00', 'Announced pool survives a fresh runtime from saved disk');

    // The following payout amounts are synthetic browser-fixture edits, not shipped defaults.
    await page.locator('#empireReward1').fill('1000.00');
    const partialRewards = await validate();
    check(!partialRewards.ok, 'Partial payout schedule is rejected');
    check(await page.locator('#empireReward1').inputValue() === '1000.00', 'Rejected reward draft remains editable');
    const payoutFixture=['1000.00','500.00','250.00','100.00','50.00','40.00','30.00','20.00','10.00','0.00'];
    for(let index=0;index<10;index++)await page.locator('#empireReward'+(index+1)).fill(payoutFixture[index]);
    check(await text('#empireAllocatedTotal') === '$2,000.00', 'Allocation sums ten exact-cent inputs');
    check(await text('#empireRemainingTotal') === '$500.00', 'Remaining amount follows announced pool');
    const wrongTotal = await validate(); check(!wrongTotal.ok, 'Rewards must total the pool');
    await page.locator('#empireUseRewardsTotal').click();
    check(await page.locator('#empirePrizePool').inputValue() === '2000.00', 'Explicit action adopts rewards total as pool');
    check(await text('#empireRemainingTotal') === '$0.00', 'Exact allocation leaves no remainder');
    const rewardsPreview = await validate();
    check(rewardsPreview.prize_pool.rewards_configured && rewardsPreview.prize_pool.rewards['10'] === '$0.00', 'Verified preview preserves an explicit zero reward');
    check(await page.locator('#empirePreviewRewardsList li').count() === 10, 'Review presents all ten rewards');
    await publish();
    const rewardRestart = await (await context.request.get(base+'/_fixture/restarted-public')).json();
    check(rewardRestart.prize_pool.rewards['1'] === '$1,000.00', 'Placement rewards survive a fresh runtime');
    await publicPage.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await publicPage.waitForFunction(() => document.querySelector('[data-empire-prize="1"]').textContent === '$1,000.00');
    check(await publicPage.locator('[data-empire-prize="1"]').textContent() === '$1,000.00', 'Published first-place reward reaches public podium');
    check(await publicPage.locator('[data-empire-row-prize="10"]').textContent() === '$0.00', 'Open slot preserves explicit zero reward');
    check((await publicPage.locator('#empireRewardsNote').textContent()).includes('share'), 'Public reward copy explains shared provider places');
    await publicPage.close();
    await page.locator('#empireEnd').fill('2026-12-28T18:00');
    check(await page.locator('#empirePrizePool').inputValue() === '', 'Changing the race window clears carried pool');
    check(await page.locator('[data-empire-reward]').evaluateAll(nodes=>nodes.every(node=>node.value==='')), 'Changing the race window clears carried rewards');
    const mismatch = await validate();
    check(mismatch.ok && !mismatch.publishable, 'Real backend rejects mismatched dates for publication');
    check(await page.locator('#empireValidation').isVisible(), 'Mismatch comparison remains readable');
    check((await text('#empirePreviewProvider')).includes('Dec 30'), 'Mismatch shows actual provider end');
    check(await text('#empireSavedWindow') === publishedWindow, 'Validation never changes published dates');
    check(await page.locator('#empirePublish').isDisabled(), 'Mismatch cannot publish');
    await page.locator('#empireUseProviderDates').click();
    check(await page.locator('#empireEnd').inputValue() === '2026-12-30T19:00', 'Use provider dates fills exact cutoff');
    check(await page.locator('#empirePrizePool').inputValue() === '2000.00', 'Exact current-race dates can restore its known announcement');
    check(await page.locator('#empireReward1').inputValue() === '', 'Adopting provider dates never invents a payout split');
    check(await page.locator('#empirePublish').isDisabled(), 'Adopting dates requires revalidation');

    let releasePreview;
    const previewGate = new Promise(resolve => { releasePreview = resolve; });
    await page.route('**/admin/empiredrop/preview', async route => { await previewGate; await route.continue(); });
    await page.locator('#testEmpireConnection').click();
    check(await page.locator('#empireRaceLink').isDisabled() && await page.locator('#empireEnd').isDisabled(), 'Draft fields freeze during validation');
    releasePreview();
    await page.waitForFunction(() => !document.getElementById('empirePublish').disabled);
    await page.unroute('**/admin/empiredrop/preview');
    check((await text('#empirePreviewCurrency')) === 'Native USD', 'Native USD identified');
    check(await text('#empirePreviewCount') === '8', 'Preview confirms actual participant count');
    check(await text('#empirePreviewLimit') === '10 positions', 'Preview confirms provider capacity');
    const sidebarGap = await page.evaluate(() => document.querySelector('.empire-results').getBoundingClientRect().top - document.getElementById('empirePublished').getBoundingClientRect().bottom);
    check(sidebarGap >= 0 && sidebarGap <= 24, 'Opening the long preview does not create a blank sidebar gap');
    await screenshot('admin-empire-validated.png');
    await page.locator('#empireEnd').fill('2026-12-30T18:00');
    check(await page.locator('#empirePublish').isDisabled(), 'Editing validated draft invalidates its ticket');
    await page.locator('#empireEnd').fill('2026-12-30T19:00'); await validate();
    const beforePublish = navigations;
    const published = await publish();
    check(navigations === beforePublish, 'Publishing does not reload or navigate');
    check(await text('#empireDraftStatus') === 'Published · all changes saved', 'Publication has confirmed feedback');
    check(await page.locator('#empireDraftForm input[name="settings_token"]').inputValue() === published.settings_token, 'Edit token updates after publication');
    check(await page.locator('#empirePublish').isDisabled(), 'Consumed preview cannot publish twice');
    check(!(await page.evaluate(() => RedAdminDrafts.isDirty(document.getElementById('empireDraftForm')))), 'Published draft has fresh dirty baseline');

    // Discovery must accept a supported mismatch, and validation must use that unsaved choice.
    await openTools(); await page.locator('#empireDiscoverRaces').click();
    await page.waitForFunction(() => document.getElementById('empireRacePicker').options.length === 3);
    check(!(await page.locator('#empireRacePicker option[value="red-next-fixture"]').isDisabled()), 'Supported race with other dates can be selected');
    await page.locator('#empireRacePicker').selectOption('red-next-fixture');
    check(await page.locator('#empirePrizePool').inputValue() === '', 'Selecting another source clears the pool');
    const selected = await validate();
    check(selected.provider_race.race_slug === 'red-next-fixture' && !selected.publishable, 'Test validates unsaved link, not published source');
    await page.locator('#empireUseProviderDates').click(); await validate(); await publish();
    check((await text('#empirePublishedName')).includes('next fixture'), 'Verified new source and calendar publish together');
    check(await text('#empirePublishedPool') === 'Not announced', 'Different race does not inherit the former pool');
    await page.locator('#empireHistory').evaluate(node => { node.open = true; });
    check(await page.locator('#empireHistoryList .archived-race').count() >= 1, 'Previous period is available in history');
    await openTools(); await page.locator('#empireCurrentPreset').click(); await validate(); await publish();
    check((await text('#empirePublishedName')).includes('$2000'), 'Current-race shortcut remains a draft until validated and published');
    check(await text('#empirePublishedPool') === '$2,000.00', 'Current shortcut restores only its approved pool');
    check(await page.locator('#empireReward1').inputValue() === '', 'Current shortcut leaves payouts unset');

    // Failed validation preserves all inputs; live status and refresh never replace them.
    await page.locator('#empireStart').fill('2026-12-31T15:00');
    const invalid = await validate(); check(!invalid.ok, 'Invalid draft is rejected by real backend');
    check(await page.locator('#empireStart').inputValue() === '2026-12-31T15:00', 'Rejected draft retains typed start');
    check(!(await page.locator('#empireStart').isDisabled()), 'Failed validation unlocks fields');
    const statusResponse = page.waitForResponse(r => new URL(r.url()).pathname === '/admin/empiredrop/status');
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await statusResponse;
    check(await page.locator('#empireStart').inputValue() === '2026-12-31T15:00', 'Status poll preserves draft');
    const beforeRefresh = navigations;
    await page.getByRole('button',{name:'Refresh published results'}).click();
    await page.locator('form[action="/admin/empiredrop/refresh"] [data-form-feedback]').waitFor();
    check(navigations === beforeRefresh, 'Refresh preserves open editor');
    check(await page.locator('#empireStart').inputValue() === '2026-12-31T15:00', 'Refresh preserves unsaved dates');
    await loadPublished();
    await openTools(); await page.locator('#empireResetMonthly').click();
    await page.waitForFunction(() => document.getElementById('empireMode').value === 'monthly');
    check(!(await page.locator('#empireStart').isVisible()), 'Monthly template hides custom inputs');
    check(await text('#empireSavedWindow') === publishedWindow, 'Monthly reset changes only the draft');
    check(await page.locator('#empirePrizePool').inputValue() === '', 'Monthly template has no carried announcement');
    check(await page.locator('#empireReward1').inputValue() === '', 'Monthly template has no carried rewards');
    await page.locator('#empireUseAutomatic').click();
    check(await page.locator('#empireRaceLink').inputValue() === '', 'Automatic selection clears link');
    await loadPublished();

    // A second dirty form must survive saving credentials; the submitted fields freeze.
    await page.locator('#empireEnd').fill('2026-12-29T19:00');
    await page.locator('#empireCredentials').evaluate(node => { node.open = true; });
    await page.locator('#empirePublicKey').fill('pk_prod_browser_fixture_replacement');
    let releaseKeys; const keyGate = new Promise(resolve => { releaseKeys = resolve; });
    await page.route('**/admin/empiredrop/keys', async route => { await keyGate; await route.continue(); });
    const keysResponse = page.waitForResponse(r => new URL(r.url()).pathname === '/admin/empiredrop/keys');
    const beforeKeys = navigations; await page.locator('#empireKeysForm button[type="submit"]').click();
    check(await page.locator('#empirePublicKey').isDisabled(), 'Credential fields freeze while save is pending');
    releaseKeys(); await keysResponse; await page.unroute('**/admin/empiredrop/keys');
    await page.waitForFunction(() => !document.getElementById('empirePublicKey').disabled);
    check(navigations === beforeKeys, 'Saving secondary form does not navigate away from race draft');
    check(await page.locator('#empireEnd').inputValue() === '2026-12-29T19:00', 'Race draft survives saving credentials');
    check(await page.locator('#empirePublicKey').inputValue() === '', 'Saved credential input cleared');
    await loadPublished(); await validate(); await publish();

    // Server conflict keeps the draft visible and requires a new review.
    await validate();
    await page.route('**/admin/empiredrop/publish', route => route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({ok:false,error:'Changed in another session.'})}));
    await page.locator('#empirePublish').click();
    await page.locator('#empireDraftConflict').waitFor({state:'visible'});
    check((await text('#empireDraftFeedback')).includes('Changed in another session'), 'Concurrent-edit rejection is readable');
    check(await page.locator('#empireRaceLink').inputValue() !== '', 'Concurrent-edit rejection preserves link');
    check(await page.locator('#empirePublish').isDisabled(), 'Conflicted preview cannot be reused');
    await page.unroute('**/admin/empiredrop/publish'); await loadPublished();

    await page.goto(base+'/admin?tab=race',{waitUntil:'networkidle'});
    await page.route('**/admin/schedule-defaults',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({ok:true,shuffle:{start_input:'2026-12-08T18:00',end_input:'2026-12-15T18:00'}})}));
    await page.locator('#shuffleResetWeek').click();
    await page.waitForFunction(()=>document.getElementById('f-start_et').value==='2026-12-08T18:00');
    check(await page.locator('#f-end_et').inputValue()==='2026-12-15T18:00','Current-week reset uses fresh server dates');
    await page.unroute('**/admin/schedule-defaults');

    await page.setViewportSize({width:1920,height:1080});
    await page.goto(base+'/admin?tab=empiredrop',{waitUntil:'networkidle'});
    await noOverflow('Admin Empire 1920px');
    const wide = await page.locator('.admin-main').boundingBox();
    check(wide.width >= 1550, 'Wide desktop uses the available administration canvas');
    check((await page.locator('#empireDatesTitle').boundingBox()).y < 450, 'Wide desktop editor remains above the fold');
    await screenshot('admin-empire-1920.png');
    await page.goto(base+'/?provider=empiredrop#leaderboard',{waitUntil:'networkidle'});
    await noOverflow('Public Empire 1920px'); await screenshot('public-empire-1920.png');

    for (const width of [375,390]) {
      await page.setViewportSize({width,height:812});
      for (const tab of ['overview','shuffle','empiredrop','race','players','settings']) {
        await page.goto(base+'/admin?tab='+tab,{waitUntil:'networkidle'}); await noOverflow(`Admin ${tab} ${width}px`);
        if(tab==='empiredrop'){
          await screenshot(width===375?'admin-empire-mobile.png':'admin-empire-390.png');
          check(await page.locator('#empireRaceLink').evaluate(node=>node.scrollWidth<=node.clientWidth+1),`Race URL wraps at ${width}px`);
          check(await page.locator('#empireReward10').isVisible(),`All10 reward fields are accessible at ${width}px`);
        }
        if(tab==='empiredrop'&&width===375){
          await page.locator('#empireEnd').fill('2026-12-28T18:00'); await validate();
          await noOverflow('Mobile mismatch comparison');
          await screenshot('admin-empire-mismatch-mobile.png');
        }
      }
      await page.goto(base+'/?provider=empiredrop#leaderboard',{waitUntil:'networkidle'});
      await noOverflow(`Public Empire ${width}px`);
      const bounds=await page.locator('#empireCountdown').evaluate(node=>({content:node.scrollWidth,box:node.clientWidth}));
      check(bounds.content<=bounds.box+1,`Countdown fits ${width}px`);
      if(width===375)await screenshot('public-empire-mobile.png');
      else await screenshot('public-empire-390.png');
    }
    check(errors.length===0,'No browser runtime errors: '+errors.join('; '));
    console.log(JSON.stringify({ok:true,checks,browser:'Chromium',desktop:['1440x1050','1920x1080'],mobile:['375x812','390x812'],screenshots:output}));
  } catch(error) {
    await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}); throw error;
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
