'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const RELEASE = 'fixture-release';
const players = count => Array.from({length: count}, (_, index) => ({
  rank: index + 1, username: `P${index}******`, wager: '$123.45', prize: index < 15 ? '$25.00' : '—',
}));
const period = (id, overrides = {}) => ({
  id, label: 'Nov 20 – Dec 1, 2026', cadence: 'Saved race dates',
  start_et: 'Nov 20, 2026, 6:00 PM EST', end_et: 'Dec 1, 2026, 6:00 PM EST',
  rows: players(3), status: 'ready', origin: 'shuffle', count: 3,
  message: '', updated_et: 'Dec 2, 2026, 8:00 AM EST', prizes_known: true,
  ...overrides,
});
const feed = (weeks, selected = weeks[0]) => ({release: RELEASE, weeks, selected, interval: 90});

// Execute the complete production controller, including its immediate request
// and scheduled refreshes. This DOM retains links, options, rows, and focus.
async function historyPage(initial) {
  const nodes = new Map(), timers = new Map(), requests = [], listeners = new Map();
  let timerId = 0, next = initial, document;
  class Element {
    constructor(tag = 'div') {
      this.tagName = tag.toUpperCase(); this.children = []; this.dataset = {};
      this.attrs = new Map(); this._text = ''; this._value = ''; this.hidden = false;
      this.className = ''; this.replacements = 0;
    }
    set textContent(value) { this._text = String(value); this.children = []; }
    get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
    set href(value) { this.attrs.set('href', String(value)); }
    get href() { return this.attrs.get('href') || ''; }
    set value(value) { this._value = String(value); }
    get value() { return this._value; }
    get options() { return this.children.filter(child => child.tagName === 'OPTION'); }
    get rows() { return this.children.filter(child => child.tagName === 'TR'); }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; this._text = ''; this.replacements++; }
    setAttribute(key, value) { this.attrs.set(key, String(value)); }
    removeAttribute(key) { this.attrs.delete(key); }
    getAttribute(key) { return this.attrs.has(key) ? this.attrs.get(key) : null; }
    querySelectorAll(selector) {
      const found = [];
      for (const child of this.children) {
        if (selector === '[data-week]' ? 'week' in child.dataset : child.tagName.toLowerCase() === selector) found.push(child);
        found.push(...child.querySelectorAll(selector));
      }
      return found;
    }
    focus() { document.activeElement = this; }
  }
  class Option extends Element {
    constructor(label, value) { super('option'); this.textContent = label; this.value = value; }
  }
  function node(name, tag = 'div') {
    if (!nodes.has(name)) nodes.set(name, new Element(tag));
    return nodes.get(name);
  }
  const main = new Element('main'); main.dataset.selectedWeek = initial.selected?.id || 'initial-period';
  for (const id of ['historyTitle','historyWindow','historyStatus','historyMessage','historyCount','historyChecked','historyPrizeNote','historyNetwork']) node(id);
  node('historyWeeks', 'nav'); node('historyWeekSelect', 'select'); node('historyPrevious', 'a'); node('historyNext', 'a'); node('historyRows', 'tbody');
  document = {
    hidden: false, activeElement: null, body: {dataset: {release: RELEASE}},
    querySelector: selector => selector === '.history-page' ? main : null,
    getElementById: name => nodes.get(name), createElement: tag => new Element(tag),
    addEventListener: (type, handler) => listeners.set(type, handler),
  };
  const context = vm.createContext({document, Option, AbortController,
    setTimeout: (callback, delay) => { const id = ++timerId; timers.set(id, {callback, delay}); return id; },
    clearTimeout: id => timers.delete(id),
    fetch: async (url, options) => {
      requests.push({url, options});
      if (next instanceof Error) throw next;
      const reply = next;
      return {ok: !reply.httpError, headers: {get: key => key === 'content-type' ? reply.contentType || 'application/json' : null}, json: async () => reply};
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/history.js'), 'utf8'), context);
  await new Promise(resolve => setImmediate(resolve));
  return {
    nodes, document, requests,
    delays: () => [...timers.values()].map(timer => timer.delay),
    async refresh(reply) {
      next = reply;
      const timer = [...timers.values()].find(timer => timer.delay === 90000);
      assert.ok(timer, 'A 90-second retry or refresh is scheduled');
      await timer.callback();
    },
    async visibility(hidden) {
      document.hidden = hidden; listeners.get('visibilitychange')();
      await new Promise(resolve => setImmediate(resolve));
    },
  };
}

test('one completed custom period renders with both step links disabled', async () => {
  const custom = period('custom-1795215600-1796166000');
  const page = await historyPage(feed([custom]));
  const links = page.nodes.get('historyWeeks').querySelectorAll('a');
  assert.equal(links.length, 1);
  assert.equal(links[0].dataset.week, custom.id);
  assert.equal(links[0].getAttribute('aria-current'), 'page');
  assert.match(links[0].textContent, /Saved race dates/);
  assert.equal(page.nodes.get('historyWeekSelect').options.length, 1);
  assert.equal(page.nodes.get('historyWeekSelect').value, custom.id);
  for (const id of ['historyPrevious','historyNext']) {
    assert.equal(page.nodes.get(id).getAttribute('href'), null);
    assert.equal(page.nodes.get(id).getAttribute('aria-disabled'), 'true');
  }
  assert.equal(page.nodes.get('historyRows').rows.length, 3);
  assert.equal(page.nodes.get('historyTitle').textContent, custom.label);
  assert.equal(page.nodes.get('historyWindow').textContent, `${custom.start_et} → ${custom.end_et}`);
  assert.equal(page.nodes.get('historyNetwork').hidden, true);
  assert.deepEqual(page.delays(), [90000]);
  assert.equal(page.requests[0].url, '/history-state?week=' + custom.id);
});

test('four-period navigation retains the selected period, masked rows, and an unsubmitted picker choice', async () => {
  const weeks = ['newest','selected','older','oldest'].map(id => period(id, {label: id}));
  const page = await historyPage(feed(weeks, weeks[1]));
  assert.equal(page.nodes.get('historyWeeks').querySelectorAll('a').length, 4);
  assert.equal(page.nodes.get('historyPrevious').href, '/history?week=older');
  assert.equal(page.nodes.get('historyNext').href, '/history?week=newest');
  assert.equal(page.nodes.get('historyPrevious').getAttribute('aria-disabled'), null);
  assert.equal(page.nodes.get('historyNext').getAttribute('aria-disabled'), null);
  assert.equal(page.nodes.get('historyWeeks').querySelectorAll('a').find(link => link.getAttribute('aria-current') === 'page').dataset.week, 'selected');
  assert.deepEqual(page.nodes.get('historyRows').rows.map(row => row.children[1].textContent), weeks[1].rows.map(row => row.username));
  assert.equal(page.nodes.get('historyRows').rows[0].children[0].textContent, '01');

  const picker = page.nodes.get('historyWeekSelect'); picker.value = 'older';
  page.nodes.get('historyWeeks').querySelectorAll('a')[2].focus();
  const changed = [period('just-closed'), ...weeks.slice(1)];
  await page.refresh(feed(changed, changed[1]));
  assert.equal(picker.value, 'older', 'Polling must preserve a pending native picker selection');
  assert.equal(page.document.activeElement.dataset.week, 'older');
  assert.equal(page.nodes.get('historyTitle').textContent, 'selected');
  assert.equal(page.nodes.get('historyNext').href, '/history?week=just-closed');
});

test('saved snapshot refreshes into confirmed top 25 with updated provenance and counts', async () => {
  const saved = period('custom-period', {origin: 'snapshot', status: 'partial', rows: players(5), count: 5,
    message: 'Saved standings are visible while final results are checked.', prizes_known: false});
  const page = await historyPage(feed([saved]));
  assert.equal(page.nodes.get('historyStatus').textContent, 'Saved standings');
  assert.equal(page.nodes.get('historyCount').textContent, '5 saved places · final top 25 awaiting confirmation');
  assert.equal(page.nodes.get('historyRows').rows.length, 5);
  assert.match(page.nodes.get('historyPrizeNote').textContent, /No matching prize schedule/);
  assert.equal(page.nodes.get('historyMessage').hidden, false);

  const confirmed = period(saved.id, {rows: players(25), count: 40, updated_et: 'Dec 2, 2026, 8:30 AM EST'});
  await page.refresh(feed([confirmed]));
  assert.equal(page.nodes.get('historyStatus').textContent, 'Provider confirmed');
  assert.equal(page.nodes.get('historyCount').textContent, '40 qualifying players · showing up to 25');
  assert.equal(page.nodes.get('historyRows').rows.length, 25);
  assert.equal(page.nodes.get('historyRows').rows[24].children[0].textContent, '25');
  assert.equal(page.nodes.get('historyRows').rows[24].children[3].textContent, '—');
  assert.equal(page.nodes.get('historyChecked').textContent, 'Last checked: ' + confirmed.updated_et);
  assert.equal(page.nodes.get('historyMessage').hidden, true);
  assert.match(page.nodes.get('historyPrizeNote').textContent, /this period’s saved race settings/);
});

test('incomplete or mismatched responses retain saved rows and schedule the same 90-second retry', async () => {
  const completed = period('saved'); const valid = feed([completed]);
  const page = await historyPage(valid);
  const tbody = page.nodes.get('historyRows'), originalRows = [...tbody.rows], originalText = tbody.textContent;
  const invalid = [
    {...valid, release: 'different-release'},
    {...valid, selected: {...completed, rows: null}},
    {...valid, weeks: []},
    {...valid, weeks: Array.from({length: 5}, (_, index) => period('extra-' + index))},
    {...valid, selected: {...completed, rows: players(26)}},
    {httpError: true},
    {contentType: 'text/html'},
    new Error('Temporary network failure'),
  ];
  for (const reply of invalid) {
    await page.refresh(reply);
    assert.equal(tbody.textContent, originalText);
    assert.deepEqual(tbody.rows, originalRows);
    assert.equal(page.nodes.get('historyNetwork').hidden, false);
    assert.match(page.nodes.get('historyNetwork').textContent, /Saved results remain visible; retrying in 90 seconds/);
    assert.deepEqual(page.delays(), [90000]);
  }
  await page.refresh(valid);
  assert.equal(page.nodes.get('historyNetwork').hidden, true);
  assert.deepEqual(tbody.rows, originalRows, 'Unchanged valid rows do not trigger a needless rebuild');
});

test('an empty confirmed period is distinct from an unavailable result', async () => {
  const loading = period('empty-period', {rows: [], count: null, status: 'loading', prizes_known: false});
  const page = await historyPage(feed([loading]));
  assert.equal(page.nodes.get('historyRows').rows.length, 1);
  assert.match(page.nodes.get('historyRows').textContent, /Results are not available yet/);
  assert.equal(page.nodes.get('historyCount').textContent, 'Waiting for the first result');
  const empty = {...loading, count: 0, status: 'ready'};
  await page.refresh(feed([empty]));
  assert.equal(page.nodes.get('historyRows').rows.length, 1);
  assert.equal(page.nodes.get('historyRows').rows[0].children[0].colSpan, 4);
  assert.equal(page.nodes.get('historyRows').textContent, 'No qualifying wagers returned for this period.');
  assert.equal(page.nodes.get('historyCount').textContent, '0 qualifying players · showing up to 25');
});

test('hidden history pages pause polling and resume without adding duplicate timers', async () => {
  const page = await historyPage(feed([period('saved')]));
  const requests = page.requests.length;
  await page.visibility(true);
  assert.equal(page.requests.length, requests);
  assert.deepEqual(page.delays(), []);
  await page.visibility(false);
  assert.equal(page.requests.length, requests + 1);
  assert.deepEqual(page.delays(), [90000]);
});
