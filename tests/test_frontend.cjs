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
 assert.match(publicController,/Number\(schedule\?\.start_time\)/);
 assert.match(publicController,/Number\(schedule\?\.end_time\)/);
 assert.doesNotMatch(html,/Auto-repeat Tuesday 6 PM Eastern/);
});

test('EmpireDrop renders a real second-by-second clock and both provider headers match',()=>{
 const html=read('templates/index.html');
 const source=read('static/empiredrop.js');
 assert.match(html,/countdown\('empireCountdown'/);
 assert.match(html,/id="empireClockLabel"/);
 assert.match(html,/id="raceTitle">RedHunllef Wager Race/);
 assert.match(source,/function renderCountdown\(/);
 assert.match(source,/RedRaceClock\.render/);
 assert.match(source,/addEventListener\('race:tick'/);
 assert.doesNotMatch(source,/setInterval\(/);
 assert.match(read('static/app.js'),/setInterval\(clock, 1000\)/);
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
function empirePoolController(pool, options = {}) {
 let browserNow = options.browserNow ?? 1796069000000;
 class BrowserDate extends Date { static now() { return browserNow; } }
 let intervals = 0;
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
  history:{state:null,replaceState(_state,_title,url){window.location.href=String(url);}},setInterval(){intervals++;},addEventListener(){}};
 const context=vm.createContext({document,window,URL,Intl,Date:BrowserDate,console});
 vm.runInContext(read('static/race-clock.js'),context);
 vm.runInContext(read('static/empiredrop.js'),context);
 return {text:()=>node('empirePrizeAmount').textContent,announced:()=>node('empirePrizeSummary').dataset.announced,
  emit:value=>events.get('empiredrop:update')({detail:{...base,...value}}),click:name=>node(name).click(),
  prize:rank=>node(rank<=3?`[data-empire-prize="${rank}"]`:`[data-empire-row-prize="${rank}"]`).textContent,
  rewardsNote:()=>node('empireRewardsNote').textContent,
  part:key=>node('empireCountdown:[data-clock-part="'+key+'"]').textContent,
  tick:now=>events.get('race:tick')({detail:{now}}),
  advance:milliseconds=>{browserNow+=milliseconds;events.get('visibilitychange')();},
  intervals:()=>intervals};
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


function sharedClock() {
 const context=vm.createContext({});
 vm.runInContext(read('static/race-clock.js'),context);
 return context.RedRaceClock;
}

test('shared countdown handles every race phase and invalid dates',()=>{
 const clock=sharedClock(),period={start_time:1000,end_time:5000};
 assert.equal(clock.calculate(period,900).phase,'upcoming');
 assert.equal(clock.calculate(period,900).remaining,100);
 assert.equal(clock.calculate(period,1000).phase,'active');
 assert.equal(clock.calculate(period,5000).phase,'ended');
 assert.equal(clock.calculate(period,6000).text,'Race complete');
 for(const invalid of [{},null,{start_time:0,end_time:2000},{start_time:1000,end_time:999},
                       {start_time:'wrong',end_time:2000},{start_time:1000,end_time:Infinity}]) {
  const state=clock.calculate(invalid,1500);
  assert.equal(state.phase,'unconfigured');
  assert.equal(state.text,'Race dates unavailable');
  assert.equal(state.remaining,0);
 }
 assert.equal(clock.calculate(period,NaN).phase,'unconfigured');
});

test('countdown seconds remain explicit through minute, day, and end boundaries',()=>{
 const clock=sharedClock(),period={start_time:1,end_time:200000};
 let value=clock.calculate(period,period.end_time-86400);
 assert.equal(value.parts.days,'01');assert.equal(value.parts.hours,'00');
 assert.equal(value.parts.minutes,'00');assert.equal(value.parts.seconds,'00');
 value=clock.calculate(period,period.end_time-60);
 assert.equal(value.parts.minutes,'01');assert.equal(value.parts.seconds,'00');
 value=clock.calculate(period,period.end_time-59);
 assert.equal(value.parts.minutes,'00');assert.equal(value.parts.seconds,'59');
 value=clock.calculate(period,period.end_time-.1);
 assert.equal(value.parts.seconds,'01');
 value=clock.calculate(period,period.end_time);
 assert.equal(value.parts.seconds,'00');assert.equal(value.phase,'ended');
});

test('shared countdown preserves long periods and absolute DST boundaries',()=>{
 const clock=sharedClock();
 assert.equal(clock.calculate({start_time:1,end_time:123*86400+1},1).parts.days,'123');
 const start=Date.parse('2026-03-03T23:00:00Z')/1000;
 const end=Date.parse('2026-03-10T22:00:00Z')/1000;
 const spring=clock.calculate({start_time:start,end_time:end},start);
 assert.equal(spring.remaining,167*3600);
 assert.equal(spring.parts.days,'06');assert.equal(spring.parts.hours,'23');
});

test('Empire clock uses server alignment despite a wrong browser clock',()=>{
 const early=empirePoolController(undefined,{browserNow:Date.parse('2020-01-01T00:00:00Z')});
 const late=empirePoolController(undefined,{browserNow:Date.parse('2040-01-01T00:00:00Z')});
 for(const field of ['days','hours','minutes','seconds']) assert.equal(early.part(field),late.part(field));
 early.tick(1798675140);assert.equal(early.part('minutes'),'01');assert.equal(early.part('seconds'),'00');
 early.tick(1798675141);assert.equal(early.part('minutes'),'00');assert.equal(early.part('seconds'),'59');
 const priorSeconds=Number(late.part('seconds'));
 late.advance(1000);
 assert.equal(late.part('seconds'),String((priorSeconds+59)%60).padStart(2,'0'));
});

test('provider switches reuse the shared tick without adding timer loops',()=>{
 const page=empirePoolController(undefined);
 for(let i=0;i<10;i++){page.click('shuffleTab');page.click('empireTab');}
 assert.equal(page.intervals(),0);
 page.tick(1798675140);
 assert.equal(page.part('minutes'),'01');assert.equal(page.part('seconds'),'00');
});


test('shared countdown keeps zero digits visible and avoids unchanged text writes',()=>{
 const clock=sharedClock(),fields=new Map(),attributes=new Map();let writes=0,queries=0;
 function field(selector){
  if(!fields.has(selector)){
   let value='';fields.set(selector,{hidden:false,get textContent(){return value;},set textContent(next){writes++;value=String(next);}});
  }
  return fields.get(selector);
 }
 const element={querySelector:selector=>{queries++;return field(selector);},
  getAttribute:key=>attributes.get(key),setAttribute:(key,value)=>{writes++;attributes.set(key,value);}};
 const period={start_time:1,end_time:100000};
 clock.render(element,period,99940);
 assert.equal(field('[data-clock-part="minutes"]').textContent,'01');
 assert.equal(field('[data-clock-part="seconds"]').textContent,'00');
 assert.equal(field('[data-clock-grid]').hidden,false);
 assert.equal(field('[data-clock-state]').hidden,true);
 const before=writes;
 clock.render(element,period,99940);
 assert.equal(writes,before,'Identical clock state writes no text or label again');
 assert.equal(queries,6,'The renderer caches its six field references');
 clock.render(element,period,100000);
 assert.equal(field('[data-clock-grid]').hidden,true);
 assert.equal(field('[data-clock-state]').hidden,false);
 assert.equal(field('[data-clock-state]').textContent,'Race complete');
 clock.render(element,{start_time:100100,end_time:100200},100000);
 assert.equal(field('[data-clock-grid]').hidden,false);
 assert.match(attributes.get('aria-label'),/^Race starts in /);
});

test('Empire tab and visibility repaints retain the shared latency-adjusted clock',()=>{
 const page=empirePoolController(undefined,{browserNow:Date.parse('2020-01-01T00:00:00Z')});
 // Model the main feed's midpoint correction after a five-second response.
 page.tick(1796069002.5);
 assert.equal(page.part('seconds'),'38');
 page.click('shuffleTab');page.click('empireTab');
 assert.equal(page.part('seconds'),'38','Tab switching must not return to the unadjusted feed timestamp');
 page.advance(1000);
 assert.equal(page.part('seconds'),'37','Visibility repaint advances from the same shared alignment');
});
