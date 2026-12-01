'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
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
 assert.ok(read('templates/admin_empiredrop.html').includes('name="settings_token"'));
 assert.ok(source.includes("'/admin/empiredrop/preview'"));
 assert.ok(source.includes("'/admin/empiredrop/publish'"));
 assert.doesNotMatch(source,/location\.(reload|assign)\(/);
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
 assert.match(controller,/text\('empireSavedWindow', windowText\(schedule\)\)/);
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
test('admin exposes current race, monthly template, and verified publication',()=>{
 assert.match(read('templates/admin_empiredrop.html'),/empireResetMonthly/);
 assert.match(read('templates/admin_race.html'),/shuffleResetWeek/);
 assert.match(read('templates/admin_empiredrop.html'),/empireCurrentPreset/);
 assert.match(read('templates/admin_empiredrop.html'),/Use automatic selection/);
 assert.match(read('templates/admin_empiredrop.html'),/id="empirePublish" disabled/);
 assert.doesNotMatch(read('templates/admin_empiredrop.html'),/legacy|deprecated|date-range affiliate/i);
 assert.match(read('templates/admin_empiredrop.html'),/name="race_link"/);
 assert.match(read('static/admin-empiredrop.js'),/admin\/empiredrop\/races/);
});

test('public browser connection notice is shared by both provider panels',()=>{
 const html=read('templates/index.html');
 const notice=html.indexOf('id="networkError"');
 assert.ok(notice>0 && notice<html.indexOf('id="shuffleBoard"'));
 assert.equal((html.match(/id="networkError"/g)||[]).length,1);
});

test('public Empire capacity and custom-period copy use verified state',()=>{
 const html=read('templates/index.html'), source=read('static/empiredrop.js');
 assert.match(html,/empire_capacity/);
 assert.match(html,/range\(4,empire_limit\+1\)/);
 assert.doesNotMatch(html,/EmpireDrop · Top 15/);
 assert.match(source,/board\.rows_limit \|\| board\.provider_race\?\.provider_rows_limit/);
 assert.match(source,/function renderCapacity\(board\)/);
 assert.match(source,/setText\('empireDescription'/);
});

test('official Empire links select the provider and validate the source origin',()=>{
 const html=read('templates/index.html'), source=read('static/empiredrop.js');
 assert.match(html,/request\.args\.get\('provider'\) == 'empiredrop'/);
 assert.match(source,/searchParams\.get\('provider'\) === 'empiredrop'/);
 assert.match(source,/url\.origin !== 'https:\/\/empiredrop\.com'/);
 assert.match(source,/url\.username \|\| url\.password/);
});

test('public Empire pool is rendered from its announcement with one official payout link',()=>{
 const html=read('templates/index.html');
 assert.match(html,/empire_pool = data\.empiredrop\.prize_pool/);
 assert.match(html,/id="empirePrizeAmount">\{\{ empire_pool\.formatted/);
 assert.equal((html.match(/id="empireSourceLink"/g)||[]).length,1);
 assert.match(html,/View official payout details/);
 assert.doesNotMatch(html,/No announced prize schedule|10 paid places/);
 assert.doesNotMatch(read('static/empiredrop.js'),/2,000|2000\.00/);
});

// Execute the actual controller against a minimal DOM. Browser coverage checks
// its real layout; these cases isolate announcement changes from provider rows.
function empirePoolController(pool) {
 const events=new Map(),nodes=new Map();
 function node(name) {
  if(!nodes.has(name)) {
   const attributes=new Map(),handlers=new Map();
   nodes.set(name,{textContent:'',hidden:false,dataset:{},tabIndex:0,
    getAttribute:key=>attributes.get(key),setAttribute:(key,value)=>attributes.set(key,String(value)),
    removeAttribute:key=>attributes.delete(key),classList:{toggle(){}},focus(){},
    querySelectorAll:()=>[],querySelector:selector=>node(name+':'+selector),closest:()=>null,append(){},
    addEventListener:(type,fn)=>handlers.set(type,fn),click:()=>handlers.get('click')?.()});
  }
  return nodes.get(name);
 }
 node('shuffleTab').setAttribute('aria-controls','shuffleBoard');
 node('empireTab').setAttribute('aria-controls','empireBoard');
 const base={rows:[],schedule:{mode:'custom',start_time:1796068800,end_time:1798675200},prize_pool:pool};
 const document={hidden:false,body:{dataset:{bootstrap:JSON.stringify({empiredrop:base,site:{race_description:'Shuffle race'},server_time:1796069000})}},
  getElementById:node,querySelector:selector=>selector.startsWith('[data-empire-')?node(selector):null,
  addEventListener:(type,fn)=>events.set(type,fn)};
 const window={location:{href:'https://example.test/?provider=empiredrop'},
  history:{state:null,replaceState(_state,_title,url){window.location.href=String(url);}},setInterval(){},addEventListener(){}};
 vm.runInNewContext(read('static/empiredrop.js'),{document,window,URL,Intl,Date,console});
 return {text:()=>node('empirePrizeAmount').textContent,announced:()=>node('empirePrizeSummary').dataset.announced,
  emit:value=>events.get('empiredrop:update')({detail:{...base,...value}}),click:name=>node(name).click(),
  prize:rank=>node(rank<=3?`[data-empire-prize="${rank}"]`:`[data-empire-row-prize="${rank}"]`).textContent,
  rewardsNote:()=>node('empireRewardsNote').textContent};
}

test('public Empire pool follows live announcements and survives provider-tab switches',()=>{
 const page=empirePoolController({announced:true,currency:'USD',formatted:'$2,000.00'});
 assert.equal(page.text(),'$2,000.00');
 page.emit({prize_pool:{announced:true,currency:'USD',formatted:'$2,750.50'}});
 assert.equal(page.text(),'$2,750.50');
 page.click('shuffleTab');page.click('empireTab');
 assert.equal(page.text(),'$2,750.50');
 page.emit({label:'Updates delayed',rows:[],prize_pool:{announced:true,currency:'USD',formatted:'$2,000.00'}});
 assert.equal(page.text(),'$2,000.00');
});

test('another or unannounced Empire race cannot retain the preceding pool',()=>{
 const page=empirePoolController({announced:true,currency:'USD',formatted:'$2,000.00'});
 page.emit({prize_pool:undefined});
 assert.equal(page.text(),'Not announced');assert.equal(page.announced(),'false');
 page.emit({prize_pool:{announced:false,currency:'USD',formatted:'$2,000.00'}});
 assert.equal(page.text(),'Not announced');
 page.emit({prize_pool:{announced:true,currency:'EUR',formatted:'€2,000.00'}});
 assert.equal(page.text(),'Not announced');
});

test('Empire place rewards follow original provider ranks including ties',()=>{
 const pool={announced:true,currency:'USD',formatted:'$2,000.00',rewards_configured:true,
  rewards:{'1':'$1,000.00','2':'$400.00','3':'$250.00','4':'$150.00','5':'$100.00','6':'$0.00'}};
 const page=empirePoolController(pool);
 const rows=[{rank:1,source_rank:1,username:'A',wager:'$500.00'},
  {rank:2,source_rank:1,username:'B',wager:'$500.00'},
  {rank:3,source_rank:4,username:'C',wager:'$250.00'},
  {rank:4,source_rank:4,username:'D',wager:'$250.00'}];
 page.emit({rows,rows_limit:10});
 assert.equal(page.prize(1),'$1,000.00');
 assert.equal(page.prize(2),'$1,000.00','Tied first place shows the same announced place reward');
 assert.equal(page.prize(3),'$150.00','Podium reward follows source rank rather than display position');
 assert.equal(page.prize(4),'$150.00','Table reward follows the tied source rank');
 assert.equal(page.prize(5),'$100.00','An open position uses its own rank');
 assert.equal(page.prize(6),'$0.00','An explicitly configured zero remains visible');
 assert.equal(page.prize(7),'—','Unconfigured ranks are never invented');
 assert.match(page.rewardsNote(),/Players tied at the same provider place share that place’s reward/);
});

test('Empire place rewards refresh and clear with their race configuration',()=>{
 const page=empirePoolController({announced:true,currency:'USD',formatted:'$2,000.00'});
 const rows=[{rank:1,username:'A',wager:'$100.00'}];
 page.emit({rows,rows_limit:10});
 assert.equal(page.prize(1),'—');
 page.emit({rows,rows_limit:10,prize_pool:{announced:true,currency:'USD',formatted:'$2,000.00',
  rewards_configured:true,rewards:{'1':'$999.99','10':'$0.00'}}});
 assert.equal(page.prize(1),'$999.99');assert.equal(page.prize(10),'$0.00');
 page.emit({rows,rows_limit:10,prize_pool:{announced:true,currency:'USD',formatted:'$2,000.00',
  rewards_configured:false,rewards:{'1':'$999.99'}}});
 assert.equal(page.prize(1),'—');assert.equal(page.prize(10),'—');
 assert.match(page.rewardsNote(),/have not been set/);
 page.emit({rows,rows_limit:10,prize_pool:undefined});
 assert.equal(page.prize(1),'—');
});
