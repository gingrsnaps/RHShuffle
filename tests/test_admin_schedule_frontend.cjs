'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Run the shipped draft and date-shortcut handlers with controlled form values
// and network completion, so a slow response can race with real input changes.
function editor({pending = false, other = false} = {}) {
  const nodes = new Map(), forms = [], timers = new Map(), toasts = [], calls = [];
  let timerId = 0, fetchHandler;
  class Event {
    constructor(type, options = {}) { Object.assign(this, {type, bubbles: false, defaultPrevented: false, button: 0}, options); }
    preventDefault() { this.defaultPrevented = true; }
  }
  class Target {
    constructor(tag = 'DIV') { this.tagName = tag; this.listeners = new Map(); this.dataset = {}; this.value = ''; this.disabled = false; this.parent = null; this.fields = []; }
    addEventListener(type, handler) { if (!this.listeners.has(type)) this.listeners.set(type, []); this.listeners.get(type).push(handler); }
    emit(type, options = {}) {
      const event = options instanceof Event ? options : new Event(type, options);
      event.target ||= this;
      const work = (this.listeners.get(type) || []).map(handler => handler(event));
      if (event.bubbles && this.parent) this.parent.emit(type, event);
      return {event, done: Promise.all(work)};
    }
    dispatchEvent(event) { this.emit(event.type, event); return !event.defaultPrevented; }
    querySelectorAll(selector) { return selector === '[name^="prize_"]' ? this.fields.filter(field => field.name.startsWith('prize_')) : []; }
    closest(selector) {
      for (let node = this; node; node = node.parent) {
        if (selector === 'form' && node.tagName === 'FORM' || selector === '[data-discard-draft]' && 'discardDraft' in node.dataset) return node;
      }
      return null;
    }
  }
  function node(id, tag) { const value = new Target(tag); nodes.set(id, value); return value; }
  const form = node('raceForm', 'FORM'); form.dataset.pendingReview = String(pending); forms.push(form);
  for (const [id, name, value] of [
    ['f-start_et', 'start_et', '2026-11-24T18:00'],
    ['f-end_et', 'end_et', '2026-12-01T18:00'],
    ['prize_1', 'prize_1', '1800'],
  ]) {
    const field = node(id, 'INPUT'); field.name = name; field.value = field.initial = value; field.parent = form; form.fields.push(field);
  }
  let otherForm;
  if (other) {
    otherForm = new Target('FORM'); const field = new Target('INPUT'); field.name = 'note'; field.value = 'saved'; field.parent = otherForm; otherForm.fields.push(field); forms.push(otherForm);
  }
  node('saveLabel'); node('prizeTotal'); node('shuffleResetWeek', 'BUTTON'); node('nextRace', 'BUTTON'); node('startNow', 'BUTTON');
  const discard = new Target('A'); discard.dataset.discardDraft = ''; discard.parent = form;
  const document = new Target(); document.querySelectorAll = selector => selector === '[data-dirty]' ? forms : [];
  const window = new Target(); window.confirm = () => true;
  class FormData { constructor(target) { this.target = target; } *[Symbol.iterator]() { for (const field of this.target.fields) yield [field.name, field.value]; } }
  const source = fs.readFileSync(path.join(__dirname, '../static/app.js'), 'utf8');
  const begin = source.indexOf('  let dirty = false;'), end = source.indexOf('  if (!document.body.dataset.feed) return;');
  assert.ok(begin >= 0 && end > begin);
  const context = vm.createContext({document, window, FormData, Event, Date, Intl, AbortController,
    id: name => nodes.get(name), text: (target, value) => { if (target) target.textContent = String(value); },
    currency: value => '$' + value.toFixed(2), toast: message => toasts.push(message), queueMicrotask,
    setTimeout: (callback, delay) => { const id = ++timerId; timers.set(id, {callback, delay}); return id; },
    clearTimeout: id => timers.delete(id),
    fetch: (...args) => { calls.push(args); return fetchHandler(...args); },
  });
  vm.runInContext(source.slice(begin, end), context);
  return {
    nodes, form, otherForm, toasts, calls, drafts: context.RedAdminDrafts,
    edit(id, value) { const field = nodes.get(id); field.value = value; field.emit('input', {bubbles: true}); },
    reset() { for (const field of form.fields) field.value = field.initial; form.emit('reset'); for (const [id, task] of [...timers]) if (task.delay === 0) { timers.delete(id); task.callback(); } },
    warning() { return window.emit('beforeunload').event.defaultPrevented; },
    discard(options = {}) { document.emit('click', {target: discard, ...options}); },
    saved(target = form) { document.emit('admin:saved', {detail: {form: target}}); },
    network(handler) { fetchHandler = handler; },
    click(id) { return nodes.get(id).emit('click').done; },
  };
}

const currentWeek = {shuffle: {start_input: '2026-12-01T18:00', end_input: '2026-12-08T18:00'}};
const response = value => ({ok: true, json: async () => value});

test('an unpublished review starts dirty and remains unpublished after reset or reverting input', () => {
  const page = editor({pending: true});
  assert.equal(page.drafts.isDirty(page.form), true);
  assert.equal(page.warning(), true);
  assert.equal(page.nodes.get('saveLabel').textContent, 'Confirmation required — not published');
  page.edit('f-start_et', '2026-11-23T18:00');
  page.edit('f-start_et', '2026-11-24T18:00');
  page.reset();
  assert.equal(page.drafts.isDirty(page.form), true);
  assert.equal(page.warning(), true);
  assert.equal(page.nodes.get('saveLabel').textContent, 'Confirmation required — not published');
});

test('ordinary drafts still clear when a native reset restores their saved values', () => {
  const page = editor();
  assert.equal(page.warning(), false);
  page.edit('f-end_et', '2026-12-10T18:00');
  assert.equal(page.warning(), true);
  assert.equal(page.nodes.get('saveLabel').textContent, 'Unsaved changes');
  page.reset();
  assert.equal(page.warning(), false);
  assert.equal(page.nodes.get('saveLabel').textContent, 'All changes saved');
});

test('explicit discard suppresses only its own draft warning; modified clicks retain it', () => {
  const page = editor({pending: true, other: true});
  page.discard({ctrlKey: true});
  assert.equal(page.drafts.isDirty(page.form), true);
  page.discard({defaultPrevented: true});
  assert.equal(page.drafts.isDirty(page.form), true);
  page.otherForm.fields[0].value = 'other unsaved edit'; page.otherForm.emit('input');
  page.discard();
  assert.equal(page.drafts.isDirty(page.form), false);
  assert.equal(page.drafts.isDirty(page.otherForm), true);
  assert.equal(page.warning(), true);
  page.saved(page.otherForm);
  assert.equal(page.drafts.isDirty(page.otherForm), false);
});

test('a permitted native submit can navigate without the review warning blocking it', async () => {
  const page = editor({pending: true});
  await page.form.emit('submit', {defaultPrevented: true}).done;
  assert.equal(page.warning(), true);
  await page.form.emit('submit').done;
  assert.equal(page.warning(), false);
});

test('date shortcuts make no requests or input changes until explicitly clicked', async () => {
  const page = editor();
  assert.equal(page.calls.length, 0);
  assert.equal(page.nodes.get('f-start_et').value, '2026-11-24T18:00');
  assert.equal(page.nodes.get('f-end_et').value, '2026-12-01T18:00');
  page.network(async () => response(currentWeek));
  await page.click('shuffleResetWeek');
  assert.equal(page.calls.length, 1);
  assert.equal(page.calls[0][0], '/admin/schedule-defaults');
  assert.equal(page.nodes.get('f-start_et').value, currentWeek.shuffle.start_input);
  assert.equal(page.nodes.get('f-end_et').value, currentWeek.shuffle.end_input);
  assert.equal(page.drafts.isDirty(page.form), true);
  assert.equal(page.nodes.get('shuffleResetWeek').disabled, false);
});

test('a slow current-week response preserves date edits made while waiting', async () => {
  const page = editor(); let complete;
  page.network(() => new Promise(resolve => { complete = resolve; }));
  const pending = page.click('shuffleResetWeek');
  assert.equal(page.nodes.get('shuffleResetWeek').disabled, true);
  page.edit('f-start_et', '2026-11-20T18:00');
  page.edit('f-end_et', '2026-11-27T18:00');
  complete(response(currentWeek)); await pending;
  assert.equal(page.nodes.get('f-start_et').value, '2026-11-20T18:00');
  assert.equal(page.nodes.get('f-end_et').value, '2026-11-27T18:00');
  assert.equal(page.nodes.get('shuffleResetWeek').disabled, false);
  assert.match(page.toasts.at(-1), /newer date edits were kept/);
});

test('a current-week response cannot overwrite another explicitly chosen shortcut', async () => {
  const page = editor(); let complete;
  page.network(() => new Promise(resolve => { complete = resolve; }));
  const pending = page.click('shuffleResetWeek');
  await page.click('nextRace');
  const start = page.nodes.get('f-start_et').value, end = page.nodes.get('f-end_et').value;
  complete(response({shuffle: {start_input: '2026-12-08T18:00', end_input: '2026-12-15T18:00'}}));
  await pending;
  assert.equal(page.nodes.get('f-start_et').value, start);
  assert.equal(page.nodes.get('f-end_et').value, end);
  assert.match(page.toasts.at(-1), /newer date edits were kept/);
});

test('failed shortcut requests retain both dates and allow another attempt', async () => {
  const page = editor(); page.network(async () => ({ok: false}));
  await page.click('shuffleResetWeek');
  assert.equal(page.nodes.get('f-start_et').value, '2026-11-24T18:00');
  assert.equal(page.nodes.get('f-end_et').value, '2026-12-01T18:00');
  assert.equal(page.nodes.get('shuffleResetWeek').disabled, false);
  assert.match(page.toasts.at(-1), /dates are unchanged/);
});
