/* Focused real-browser checks against the isolated Flask UI fixture. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const playwright = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES
  ? require(path.join(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES, 'playwright')) : require('playwright');
const base = process.env.UI_FIXTURE_URL || 'http://127.0.0.1:8091';
const output = process.env.UI_SCREENSHOTS || path.resolve(__dirname, '../../user-id-ui-checks');
fs.mkdirSync(output, {recursive:true});
(async () => {
  const launch = {headless:true};
  if (process.env.UI_CHROMIUM_MODULE) {
    const {default:chromium} = await import(process.env.UI_CHROMIUM_MODULE);
    launch.executablePath = await chromium.executablePath(); launch.args = chromium.args;
  } else if (process.env.UI_CHROME_PATH) launch.executablePath = process.env.UI_CHROME_PATH;
  const browser = await playwright.chromium.launch(launch);
  const context = await browser.newContext({viewport:{width:1440,height:1050},reducedMotion:'reduce'});
  const page = await context.newPage();
  const errors = []; let checks = 0, previewRequests = 0, publishRequests = 0;
  page.on('pageerror',error=>errors.push(error.message));
  page.on('dialog',dialog=>dialog.accept());
  page.on('request',request=>{
    const route = new URL(request.url()).pathname;
    if(route==='/admin/empiredrop/preview')previewRequests++;
    if(route==='/admin/empiredrop/publish')publishRequests++;
  });
  const check = (condition,message) => {assert.ok(condition,message);checks++;};
  async function validate(){
    const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/admin/empiredrop/preview');
    await page.locator('#testEmpireConnection').click();const result=await response;
    await page.waitForFunction(()=>!document.getElementById('empireDraftForm').hasAttribute('aria-busy'));
    return result.json();
  }
  async function publish(){
    const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/admin/empiredrop/publish');
    await page.locator('#empirePublish').click();const result=await response;
    await page.waitForFunction(()=>!document.getElementById('empireDraftForm').hasAttribute('aria-busy'));
    const value=await result.json();check(result.ok()&&value.ok,'Verified fixture race publishes');return value;
  }
  async function screenshot(name){
    await page.evaluate(()=>{document.activeElement?.blur();window.scrollTo({top:0,behavior:'instant'});});
    await page.screenshot({path:path.join(output,name),fullPage:true});
  }
  async function noOverflow(label){
    check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),label+' has no horizontal overflow');
  }
  async function refreshStatus(){
    const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/admin/empiredrop/status');
    await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));await response;
  }
  try{
    const publicText=await (await context.request.get(base+'/public-state')).text();
    const publicState=JSON.parse(publicText);
    check(!publicText.includes('provider_id')&&!publicText.includes('fixture-player-'),'Public JSON contains no official provider IDs');
    check(publicState.empiredrop.rows.every(row=>/^[0-9a-f]{16}$/.test(row.id)),'Public IDs retain their salted opaque format');
    check(publicState.empiredrop.rows.every(row=>row.username.includes('*')),'Public usernames remain masked');
    const publicHTML=await (await context.request.get(base+'/?provider=empiredrop')).text();
    check(!publicHTML.includes('provider_id')&&!publicHTML.includes('fixture-player-'),'Public HTML and bootstrap contain no official provider IDs');

    await page.goto(base+'/admin',{waitUntil:'networkidle'});
    await page.locator('#username').fill('gingrsnaps');await page.locator('#password').fill('browser-fixture-password');
    await page.getByRole('button',{name:/^Sign in/}).click();await page.locator('.admin-main h1').waitFor();
    await page.goto(base+'/admin?tab=empiredrop',{waitUntil:'networkidle'});
    const adminHTML=await (await context.request.get(base+'/admin?tab=empiredrop')).text();
    check(/<code data-empire-provider-id>fixture-player-1<\/code>/.test(adminHTML),'Protected server HTML renders the official ID');
    check(await page.locator('#empireAdminRows [data-empire-provider-id]').count()===8,'Current protected standings show all eight official IDs');
    check(await page.locator('#empireAdminRows [data-empire-provider-id]').first().textContent()==='fixture-player-1','Current row has the exact provider ID');
    check((await page.locator('#empireAdminRows [data-copy-empire-id]').first().getAttribute('aria-label')).includes('Empire Player 1'),'Copy action identifies the player accessibly');
    await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async value=>{if(window.__clipboardReject)throw Error('Fixture denial');window.__copiedId=value;}}}));
    await page.locator('#empireAdminRows [data-copy-empire-id]').first().click();
    await page.waitForFunction(()=>document.querySelector('#empireAdminRows [data-copy-feedback]').textContent==='ID copied.');
    check(await page.evaluate(()=>window.__copiedId)==='fixture-player-1','Copy passes the complete official ID to the clipboard API');
    check(await page.locator('#empireAdminRows [data-copy-feedback]').first().getAttribute('aria-live')==='polite','Copy feedback is announced politely');
    await page.evaluate(()=>{window.__clipboardReject=true;});
    await page.locator('#empireAdminRows [data-copy-empire-id]').nth(1).click();
    await page.waitForFunction(()=>document.querySelectorAll('#empireAdminRows [data-copy-feedback]')[1].textContent.includes('Copy unavailable'));
    check(!(await page.locator('#empireAdminRows [data-copy-feedback]').nth(1).textContent()).includes('ID copied'),'Clipboard failure does not claim success');
    await page.evaluate(()=>{window.__clipboardReject=false;});
    await noOverflow('Desktop protected IDs');await screenshot('admin-user-ids-desktop.png');

    const preview=await validate();
    check(preview.rows[0].provider_id==='fixture-player-1','Preview JSON exposes the official ID only in the protected response');
    await page.locator('#empirePreviewPlayers').evaluate(node=>{node.open=true;});
    check(await page.locator('#empirePreviewRows [data-empire-provider-id]').count()===8,'Validation preview renders official IDs for all players');
    const beforeCopy=[previewRequests,publishRequests];
    await page.locator('#empirePreviewRows [data-copy-empire-id]').first().click();
    check(await page.evaluate(()=>window.__copiedId)==='fixture-player-1','Preview copy uses the official ID');
    check(previewRequests===beforeCopy[0]&&publishRequests===beforeCopy[1],'Preview copy never submits or publishes the draft');
    await page.evaluate(()=>{window.__previewIdNode=document.querySelector('#empirePreviewRows [data-empire-provider-id]');});
    await validate();
    check(await page.evaluate(()=>document.querySelector('#empirePreviewRows [data-empire-provider-id]')===window.__previewIdNode),'Repeated validation preserves unchanged preview row DOM');
    await screenshot('admin-user-ids-preview.png');

    await page.locator('#empireDraftTools').evaluate(node=>{node.open=true;});
    await page.locator('#empireDiscoverRaces').click();
    await page.waitForFunction(()=>document.getElementById('empireRacePicker').options.length===3);
    await page.locator('#empireRacePicker').selectOption('red-next-fixture');await validate();
    await page.locator('#empireUseProviderDates').click();await validate();await publish();
    await page.locator('#empireHistory').evaluate(node=>{node.open=true;});
    await page.locator('#empireHistoryList .archived-race').first().evaluate(node=>{node.open=true;});
    check(await page.locator('#empireHistoryList [data-empire-provider-id]').first().textContent()==='fixture-player-1','Archived standings retain the official ID from their snapshot');
    await page.locator('#empireHistoryList [data-copy-empire-id]').first().click();
    check(await page.evaluate(()=>window.__copiedId)==='fixture-player-1','Archived ID can be copied');
    await page.locator('#empireDraftTools').evaluate(node=>{node.open=true;});
    await page.locator('#empireCurrentPreset').click();await validate();await publish();
    await page.locator('#empireDraftTools').evaluate(node=>{node.open=false;});
    await page.locator('#empireHistory').evaluate(node=>{node.open=false;});
    await page.setViewportSize({width:375,height:812});
    await noOverflow('375px protected IDs');await screenshot('admin-user-ids-mobile.png');

    const malicious='<img src=x onerror="window.__idXss=1">';
    const longId='00AbC'+'dE9'.repeat(51)+'fG';
    let statusVersion=0;
    await page.route('**/admin/empiredrop/status',async route=>{
      const response=await route.fetch(),state=await response.json();
      state.label='Fixture ID status '+(++statusVersion);
      state.rows[0].provider_id=malicious;state.rows[0].username='<b>Fixture name</b>';
      delete state.rows[1].provider_id;state.rows[1].id='do-not-substitute-this-id';
      state.rows[2].provider_id=longId;
      if(state.history[0]?.rows[1])delete state.history[0].rows[1].provider_id;
      await route.fulfill({response,json:state});
    });
    await refreshStatus();
    await page.waitForFunction(value=>document.querySelector('#empireAdminRows [data-empire-provider-id]').textContent===value,malicious);
    check(await page.locator('#empireAdminRows img,#empireAdminRows b').count()===0,'Provider ID and name markup remain text after status polling');
    check(await page.evaluate(()=>window.__idXss===undefined),'Untrusted ID text cannot run script');
    const missing=page.locator('#empireAdminRows tr').nth(1);
    check(await missing.locator('.empire-id-missing').textContent()==='ID not available','Missing legacy ID is stated clearly');
    check(await missing.locator('[data-copy-empire-id]').count()===0,'Missing ID has no misleading copy action');
    check(!(await missing.textContent()).includes('do-not-substitute-this-id'),'An unrelated ID is never used as the provider ID');
    await page.locator('#empireAdminRows [data-copy-empire-id]').first().click();
    check(await page.evaluate(()=>window.__copiedId)===malicious,'Copy delegation still works after polling replaces rows');
    const longCode=page.locator('#empireAdminRows tr').nth(2).locator('[data-empire-provider-id]');
    check(await longCode.textContent()===longId,'Full 160-character ID remains intact');
    const geometry=await longCode.evaluate(node=>{const range=document.createRange();range.selectNodeContents(node);const lines=[...range.getClientRects()];const cell=node.closest('td').getBoundingClientRect();return {lines:lines.length,contained:lines.every(rect=>rect.left>=cell.left&&rect.right<=cell.right+1)};});
    check(geometry.lines>1&&geometry.contained,'Long official IDs wrap inside the player cell');
    await page.locator('#empireAdminRows tr').nth(2).locator('[data-copy-empire-id]').click();
    check(await page.evaluate(()=>window.__copiedId)===longId,'Copy preserves all 160 characters, case, and leading zeros');
    await page.evaluate(()=>{
      window.__currentCopyNode=document.querySelector('#empireAdminRows [data-copy-empire-id]');
      window.__archiveIdNode=document.querySelector('#empireHistoryList [data-empire-provider-id]');
      window.__currentCopyNode.focus();
    });
    await refreshStatus();
    await page.waitForFunction(label=>document.getElementById('empireAdminStatus').textContent===label,'Fixture ID status '+statusVersion);
    check(await page.evaluate(()=>document.activeElement===window.__currentCopyNode),'Unchanged status polling preserves Copy ID keyboard focus');
    check(await page.evaluate(()=>document.querySelector('#empireHistoryList [data-empire-provider-id]')===window.__archiveIdNode),'Unchanged archived rows retain their DOM');
    await longCode.evaluate(node=>{const range=document.createRange();range.selectNodeContents(node);const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);});
    await refreshStatus();
    await page.waitForFunction(label=>document.getElementById('empireAdminStatus').textContent===label,'Fixture ID status '+statusVersion);
    check(await page.evaluate(()=>window.getSelection().toString())===longId,'Unchanged status polling preserves manual full-ID selection');
    await page.evaluate(()=>window.getSelection().removeAllRanges());
    await noOverflow('375px maximum-length ID');
    await screenshot('admin-user-ids-long-mobile.png');
    await page.unroute('**/admin/empiredrop/status');

    await validate();
    check(await page.locator('#empirePreviewRows [data-empire-provider-id]').count()>0,'Preview contains protected IDs before session expiry');
    await page.route('**/admin/empiredrop/status',route=>route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({ok:false,error:'Session expired'})}));
    await refreshStatus();await page.waitForFunction(()=>document.getElementById('empireAdminStatus').textContent.includes('Session expired'));
    check(await page.locator('[data-empire-provider-id]').count()===0,'Session expiry clears current, preview, and archived ID nodes');
    check(await page.locator('#empirePublished').getAttribute('data-state')===null,'Session expiry removes private bootstrap data');
    check(await page.locator('[data-copy-empire-id]').count()===0,'Session expiry clears private copy controls');
    check(errors.length===0,'No browser runtime errors: '+errors.join('; '));
    console.log(JSON.stringify({ok:true,checks,browser:'Chromium',scope:'protected EmpireDrop IDs',screenshots:output}));
  }catch(error){await page.screenshot({path:path.join(output,'failure.png'),fullPage:true});throw error;}
  finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
