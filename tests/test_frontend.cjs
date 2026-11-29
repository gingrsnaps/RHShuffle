'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const root=path.join(__dirname,'..');
const read=name=>fs.readFileSync(path.join(root,name),'utf8');

test('production routes have no retired gameplay service',()=>{
 const server=read('wager_backend.py');
 assert.doesNotMatch(server,/\@app\.(get|post|route)\(['"]\/(?:play|gaming)/);
 assert.doesNotMatch(server,/CommunityBoss|boss\.summary|Gaming\(/);
});
test('both leaderboard tabs and correct referral code are present',()=>{
 const html=read('templates/index.html');
 for(const key of ['shuffleTab','empireTab','shuffleBoard','empireBoard','https://empiredrop.com/c/red']) assert.ok(html.includes(key),key);
 assert.ok(!html.includes('communityBoss'));
});
test('45 second rank arrows use provider-specific opaque IDs',()=>{
 const code=read('static/rank-motion.js');
 assert.ok(code.includes('45000'));
 assert.ok(code.includes('row.id'));
 assert.ok(code.includes('shuffle:update'));
 assert.ok(code.includes('empiredrop:update'));
});
test('configured provider polling is independent',()=>{
 const a=read('static/empiredrop.js');
 const b=read('static/app.js');
 assert.ok(a.includes('empiredrop:update'));
 assert.ok(b.includes('shuffle:update'));
 assert.ok(b.includes('empiredrop:update'));
});
test('admin frontend immediately checks status and includes form persistence safeguards',()=>{
 const source=read('static/admin-empiredrop.js');
 assert.ok(source.includes('poll();'));
 assert.ok(source.includes("mode.value = 'custom'"));
 assert.ok(read('templates/admin_empiredrop.html').includes('empire_api_token'));
});
test('mobile styles and reduced-motion support included',()=>{
 const css=read('static/dual-modern.css');
 assert.match(css,/@media\(max-width:420px\)/);
 assert.match(css,/@media\(prefers-reduced-motion:reduce\)/);
});

test('EmpireDrop uses a monthly admin schedule and publishes its saved dates',()=>{
 const html=read('templates/admin_empiredrop.html');
 const publicPage=read('templates/index.html');
 const controller=read('static/admin-empiredrop.js');
 const publicController=read('static/empiredrop.js');
 assert.match(html,/option value="monthly"/);
 assert.match(html,/empireSavedWindow/);
 assert.match(html,/empireSavedMode/);
 assert.match(publicPage,/empireRaceWindow/);
 assert.match(controller,/data\.schedule\.start_et/);
 assert.match(publicController,/schedule\?\.mode==='monthly'/);
 assert.doesNotMatch(html,/Auto-repeat Tuesday 6 PM Eastern/);
});

test('EmpireDrop renders a real second-by-second clock and both provider headers match',()=>{
 const html=read('templates/index.html');
 const source=read('static/empiredrop.js');
 assert.match(html,/id="empireCountdown"/);
 assert.match(html,/id="empireClockLabel"/);
 assert.match(html,/id="raceTitle">RedHunllef Wager Race/);
 assert.match(source,/function renderCountdown\(\)/);
 assert.match(source,/window\.setInterval/);
 assert.match(source,/1000/);
 assert.match(source,/setText\('raceTitle', 'RedHunllef Wager Race'\)/);
});
test('admin has separate reset buttons and modern/legacy race choice',()=>{
 assert.match(read('templates/admin_empiredrop.html'),/empireResetMonthly/);
 assert.match(read('templates/admin_race.html'),/shuffleResetWeek/);
 assert.match(read('templates/admin_empiredrop.html'),/api\/v1\/race\/affiliates/);
 assert.match(read('wager_backend.py'),/admin\/empiredrop\/races/);
});
