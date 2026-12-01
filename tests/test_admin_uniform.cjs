'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../static/admin-empiredrop.js'), 'utf8');
const begin = source.indexOf('  function filterPublishedPlayers() {');
const end = source.indexOf("  id('empirePlayerSearch')?.addEventListener", begin);
assert.ok(begin >= 0 && end > begin, 'Actual admin filter is available');
const filter = source.slice(begin, end) + '\nfilterPublishedPlayers();';

function row(name, providerId) {
  const values = {'.empire-player-name': name, '[data-empire-provider-id]': providerId};
  return {hidden:false, querySelector(selector) { return values[selector] == null ? null : {textContent:values[selector]}; }};
}
function run(query, rows) {
  const labels = {}, visibility = {};
  const fields = {empirePlayerSearch:{value:query}, empireAdminRows:{children:rows}};
  vm.runInNewContext(filter, {
    id: key => fields[key],
    text: (key,value) => {labels[key]=value;},
    show: (key,value) => {visibility[key]=value;},
  });
  return {labels,visibility};
}

test('Empire player search matches names and full IDs without altering either', () => {
  const rows = [row('Alice Example','00AbC-X9'),row('Bob Example','00Def-X8'),row('Legacy Player',null)];
  let result = run(' ALICE ', rows);
  assert.deepEqual(rows.map(item=>item.hidden),[false,true,true]);
  assert.equal(result.labels.empirePlayerSearchStatus,'1 of 3 players shown');
  result = run('00aBc',rows);
  assert.deepEqual(rows.map(item=>item.hidden),[false,true,true]);
  assert.equal(rows[0].querySelector('[data-empire-provider-id]').textContent,'00AbC-X9');
  assert.equal(result.visibility.empirePlayerSearchEmpty,false);
});

test('Empty and unmatched queries have truthful counts and preserve all records', () => {
  const rows = [row('Alice','private-1'),row('Legacy',null)];
  let result = run('does-not-match',rows);
  assert.deepEqual(rows.map(item=>item.hidden),[true,true]);
  assert.equal(result.labels.empirePlayerSearchStatus,'0 of 2 players shown');
  assert.equal(result.visibility.empirePlayerSearchEmpty,true);
  result = run('',rows);
  assert.deepEqual(rows.map(item=>item.hidden),[false,false]);
  assert.equal(result.labels.empirePlayerSearchStatus,'2 confirmed players');
  assert.equal(result.visibility.empirePlayerSearchEmpty,false);
  assert.equal(rows.length,2);
});

test('An existing query can be reapplied to refreshed rows, including an empty period', () => {
  const rows = [row('Alice','race-A'),row('New player','race-B')];
  let result = run('race-b',rows);
  assert.deepEqual(rows.map(item=>item.hidden),[true,false]);
  assert.equal(result.labels.empirePlayerSearchStatus,'1 of 2 players shown');
  result = run('race-b',[]);
  assert.equal(result.labels.empirePlayerSearchStatus,'0 of 0 players shown');
  assert.equal(result.visibility.empirePlayerSearchEmpty,false);
});
