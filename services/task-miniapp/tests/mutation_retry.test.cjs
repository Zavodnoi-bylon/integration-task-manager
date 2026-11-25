const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const {webcrypto} = require('node:crypto');

function harness(storage = new Map()) {
  const nodes = new Map();
  const node = selector => {
    if (!nodes.has(selector)) nodes.set(selector, {
      innerHTML: '', textContent: '', value: '', disabled: false,
      addEventListener() {}, classList: {toggle() {}, add() {}, remove() {}},
    });
    return nodes.get(selector);
  };
  const context = {
    window: {location: {search: ''}},
    sessionStorage: {
      getItem(key) {return storage.get(key) || null;},
      setItem(key, value) {storage.set(key, value);},
      removeItem(key) {storage.delete(key);},
    },
    document: {
      addEventListener() {}, querySelector: node, querySelectorAll() {return [];},
      createElement() {return {textContent: '', get innerHTML() {return this.textContent;}};},
    },
    crypto: webcrypto, TextEncoder, URLSearchParams, Uint8Array, AbortController,
    setTimeout, clearTimeout,
  };
  let source = fs.readFileSync(path.join(__dirname, '../src/dest_miniapp/web/assets/app.js'), 'utf8');
  source = source.replace(/\}\)\(\);\s*$/, 'window.test = {state, api, renderTicketDetail, mutate, setFetch: fn => fetch = fn};})();');
  vm.runInNewContext(source, context);
  const app = context.window.test;
  app.state.csrf = 'synthetic-csrf';
  app.state.me = {profile: {key: 'mephisto'}, capabilities: {}};
  return {app, node, storage};
}

const ok = body => ({ok: true, status: 200, json: async () => body});

test('unknown network result and reload reuse the same logical request key', async () => {
  const first = harness();
  let key;
  first.app.setFetch(async (_url, options) => {
    key = options.headers['Idempotency-Key'];
    throw new TypeError('response lost after commit');
  });
  const options = {method: 'POST', body: {type: 'general', body: 'Synthetic task'}};
  await assert.rejects(first.app.api('/api/tickets', options));
  const retry = harness(first.storage);
  let repeated;
  retry.app.setFetch(async (_url, opts) => {
    repeated = opts.headers['Idempotency-Key'];
    return ok({ticket_id: 7});
  });
  await retry.app.api('/api/tickets', options);
  assert.equal(repeated, key);
  await retry.app.api('/api/tickets', options);
  assert.notEqual(repeated, key, 'a confirmed new send must get a fresh key');
});

test('simultaneous identical submissions perform one HTTP request', {timeout: 5000}, async () => {
  const {app} = harness();
  let calls = 0;
  let complete;
  app.setFetch(() => {calls++; return new Promise(resolve => {complete = resolve;});});
  const options = {method: 'POST', body: {visibility: 'public', body: 'message'}};
  const one = app.api('/api/tickets/7/messages', options);
  const two = app.api('/api/tickets/7/messages', options);
  while (!complete) await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(calls, 1);
  complete(ok({message_id: 1}));
  await Promise.all([one, two]);
});

test('server error retains key but changed payload gets a separate key', async () => {
  const {app} = harness();
  const keys = [];
  app.setFetch(async (_url, opts) => {
    keys.push(opts.headers['Idempotency-Key']);
    return {ok: false, status: 503, json: async () => ({detail: 'unavailable'})};
  });
  for (const body of ['first', 'first', 'changed']) {
    await assert.rejects(app.api('/api/tickets', {method: 'POST', body: {body}}));
  }
  assert.equal(keys[0], keys[1]);
  assert.notEqual(keys[1], keys[2]);
});

test('completed ticket hides public and internal composer, reopen stays available', () => {
  const {app, node} = harness();
  app.state.me.capabilities.internal_history = true;
  app.renderTicketDetail({ticket_id: 7, ticket_type: 'general', status: 'completed', is_author: true});
  const html = node('#ticket-detail').innerHTML;
  assert.doesNotMatch(html, /id="message-form"|id="internal-message"/);
  assert.match(html, /data-action="reopen"/);
  app.renderTicketDetail({ticket_id: 7, ticket_type: 'general', status: 'review', is_author: true});
  assert.match(node('#ticket-detail').innerHTML, /id="message-form"/);
});
