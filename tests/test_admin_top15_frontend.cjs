'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Execute the shipped table/summary functions, with a small DOM that retains
// rows, controls, and focus. Provider replies contain real players only.
function controller(positions = 15) {
  let document;
  class Element {
    constructor(tag) {
      this.tagName = tag.toUpperCase(); this.children = []; this.dataset = {};
      this.attributes = new Map(); this.parentElement = null; this._text = '';
      this.className = ''; this.replacements = 0;
    }
    set textContent(value) { this._text = String(value); this.children = []; }
    get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
    append(...nodes) {
      for (const node of nodes) {
        if (node.tagName === '#FRAGMENT') this.append(...node.children);
        else { this.children.push(node); node.parentElement = this; }
      }
    }
    replaceChildren(...nodes) { this.children = []; this._text = ''; this.replacements++; this.append(...nodes); }
    setAttribute(name, value) { this.attributes.set(name, String(value)); }
    hasAttribute(name) { return this.attributes.has(name) || name === 'data-copy' && 'copy' in this.dataset; }
    get rows() { return this.children.filter(node => node.tagName === 'TR'); }
    querySelectorAll(selector) {
      const found = [];
      for (const child of this.children) {
        if (child.tagName.toLowerCase() === selector) found.push(child);
        found.push(...child.querySelectorAll(selector));
      }
      return found;
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    closest(selector) {
      for (let node = this; node; node = node.parentElement) {
        if (selector === '.table-scroll' ? node.className === 'table-scroll' : node.tagName.toLowerCase() === selector) return node;
      }
      return null;
    }
    focus() { document.activeElement = this; }
  }
  const summaryNodes = new Map();
  const body = new Element('tbody'); body.dataset.positions = String(positions);
  const scroll = new Element('div'); scroll.className = 'table-scroll'; scroll.scrollTop = 80; scroll.scrollLeft = 35; scroll.append(body);
  document = {
    activeElement: null,
    createElement: tag => new Element(tag),
    createDocumentFragment: () => new Element('#fragment'),
    querySelectorAll: selector => selector === '[data-provider-summary]' ? [...summaryNodes.values()] : [],
  };
  const source = fs.readFileSync(path.join(__dirname, '../static/app.js'), 'utf8');
  const code = source.slice(source.indexOf('  function cell('), source.indexOf('  function apply('));
  assert.ok(code.includes('function updateTable(') && code.includes('function updateProviderSummaries('));
  const context = vm.createContext({document});
  vm.runInContext(`let participantVersion = '', redVersion = '';
    let redFilters = 0;
    const filterRed = () => redFilters++;
    const text = (node, value) => { node.textContent = String(value); };
    const date = value => 'at ' + value;
    ${code}
    globalThis.render = updateTable;
    globalThis.summarize = updateProviderSummaries;
    globalThis.redFilterCount = () => redFilters;`, context);
  return {
    body, scroll, document,
    render: (rows, red = false) => context.render(body, rows, red),
    summaries(value) {
      for (const key of ['shuffle-filled', 'shuffle-source-count', 'shuffle-count', 'shuffle-window', 'shuffle-success']) {
        if (!summaryNodes.has(key)) { const node = new Element('span'); node.dataset.providerSummary = key; summaryNodes.set(key, node); }
      }
      context.summarize(value);
      return Object.fromEntries([...summaryNodes].map(([key, node]) => [key, node.textContent]));
    },
    redFilterCount: () => context.redFilterCount(),
  };
}

const players = count => Array.from({length: count}, (_, index) => ({
  rank: index + 1, username: 'PrivatePlayer' + (index + 1), wager: '$100.00',
  original_weighted_str: '$100.00', raw_wager_str: '$200.00', source: 'shuffle',
}));
const realRows = body => body.rows.filter(row => 'player' in row.dataset);
const slots = body => body.rows.filter(row => 'openPosition' in row.dataset);

test('five returned players render fifteen places without inventing records or controls', () => {
  const page = controller(); const response = players(5); const before = JSON.stringify(response);
  page.render(response);
  assert.equal(page.body.rows.length, 15);
  assert.equal(realRows(page.body).length, 5);
  assert.deepEqual(slots(page.body).map(row => Number(row.dataset.openPosition)), [6,7,8,9,10,11,12,13,14,15]);
  for (const row of slots(page.body)) {
    assert.equal(row.children.length, 6);
    assert.equal(row.children[1].textContent, 'Open position');
    assert.deepEqual(row.children.slice(2).map(cell => cell.textContent), ['—','—','—','—']);
    assert.equal(row.querySelectorAll('a').length, 0);
    assert.equal(row.querySelectorAll('button').length, 0);
  }
  assert.equal(page.body.querySelectorAll('button').length, 5);
  assert.equal(page.body.querySelectorAll('a').length, 5);
  assert.equal(JSON.stringify(response), before);
});

test('empty top fifteen shows fifteen unfilled places and no generic extra row', () => {
  const page = controller(); page.render([]);
  assert.equal(page.body.rows.length, 15);
  assert.equal(realRows(page.body).length, 0);
  assert.equal(slots(page.body).length, 15);
  assert.equal(page.body.rows[0].children[0].textContent, '01');
  assert.equal(page.body.rows[14].children[0].textContent, '15');
  assert.doesNotMatch(page.body.textContent, /No matching/);
});

test('full top fifteen and all-player views retain only their real records', () => {
  const page = controller(); page.render(players(15));
  assert.equal(page.body.rows.length, 15);
  assert.equal(slots(page.body).length, 0);
  page.body.dataset.positions = '0'; page.render(players(17));
  assert.equal(realRows(page.body).length, 17);
  assert.equal(slots(page.body).length, 0);
});

test('search and adjusted views display actual matches and use the ordinary empty state', () => {
  const page = controller(0); page.render(players(1));
  assert.equal(page.body.rows.length, 1);
  assert.equal(slots(page.body).length, 0);
  page.render([]);
  assert.equal(page.body.rows.length, 1);
  assert.equal(slots(page.body).length, 0);
  assert.match(page.body.textContent, /No matching qualifying wagers/);
  assert.equal(page.body.rows[0].children[0].colSpan, 6);
});

test('padding mode is part of the render cache even when the same empty response repeats', () => {
  const page = controller(0); page.render([]);
  page.body.dataset.positions = '15'; page.render([]);
  assert.equal(slots(page.body).length, 15);
  const replacements = page.body.replacements;
  page.render([]);
  assert.equal(page.body.replacements, replacements);
  page.body.dataset.positions = '0'; page.render([]);
  assert.equal(slots(page.body).length, 0);
  assert.equal(page.body.rows.length, 1);
});

test('refresh adjusts open positions while retaining focus and table scroll', () => {
  const page = controller(); page.render(players(5));
  page.body.rows[2].querySelector('button').focus();
  const next = players(8); next[2].wager = '$999.00';
  page.render(next);
  assert.equal(realRows(page.body).length, 8);
  assert.deepEqual(slots(page.body).map(row => Number(row.dataset.openPosition)), [9,10,11,12,13,14,15]);
  assert.equal(page.document.activeElement.dataset.copy, 'PrivatePlayer3');
  assert.equal(page.scroll.scrollTop, 80); assert.equal(page.scroll.scrollLeft, 35);
  page.render(players(2));
  assert.equal(realRows(page.body).length, 2);
  assert.equal(slots(page.body).length, 13);
});

test('Code Red rows never receive top fifteen placeholders', () => {
  const page = controller(); page.render([], true);
  assert.equal(page.body.rows.length, 1);
  assert.equal(slots(page.body).length, 0);
  assert.match(page.body.textContent, /No confirmed Code Red wagerers/);
  assert.equal(page.body.rows[0].children[0].colSpan, 4);
  assert.equal(page.redFilterCount(), 1);
});

test('race counts, dates, and last confirmation update from the same status response', () => {
  const page = controller();
  let summary = page.summaries({count: 5, diagnostics: {loaded_players: 5, received: 12},
    site: {start_et: 'Dec 1, 6 PM ET', end_et: 'Dec 8, 6 PM ET'}, jobs: {shuffle: {last_success: 100}}});
  assert.equal(summary['shuffle-filled'], '5');
  assert.equal(summary['shuffle-count'], '5');
  assert.equal(summary['shuffle-source-count'], '12');
  assert.equal(summary['shuffle-window'], 'Dec 1, 6 PM ET → Dec 8, 6 PM ET');
  assert.equal(summary['shuffle-success'], 'at 100');
  summary = page.summaries({count: 17, diagnostics: {loaded_players: 17, received: 22}});
  assert.equal(summary['shuffle-filled'], '15');
  assert.equal(summary['shuffle-source-count'], '22');
  summary = page.summaries({count: 0, diagnostics: {loaded_players: 0, received: 0}});
  assert.equal(summary['shuffle-filled'], '0');
  assert.equal(summary['shuffle-source-count'], '0');
});
