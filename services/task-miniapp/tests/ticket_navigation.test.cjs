const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function harness() {
  const nodes = new Map();
  const requests = [];
  const node = selector => {
    if (!nodes.has(selector)) nodes.set(selector, {
      innerHTML: '', textContent: '', disabled: false,
      classList: {add() {}, remove() {}, toggle() {}}, addEventListener() {},
      querySelector() {return this.innerHTML.includes('class="ticket-card') ? {} : null;},
    });
    return nodes.get(selector);
  };
  const window = {scrollY: 0, scrollTo(x, y) {this.scrollY = y;}};
  const context = {window, sessionStorage: {getItem() {return '';}},
    document: {addEventListener() {}, querySelector: node, querySelectorAll() {return [];},
      createElement() {return {textContent: '', get innerHTML() {return this.textContent;}};}},
    URLSearchParams, setTimeout() {return 0;}, clearTimeout() {}};
  let source = fs.readFileSync(path.join(__dirname, '../src/dest_miniapp/web/assets/app.js'), 'utf8');
  source = source.replace(/\}\)\(\);\s*$/, 'window.test = {state, navigate, goBack, openTicket, setApi: fn => api = fn};})();');
  vm.runInNewContext(source, context);
  const app = window.test;
  app.state.me = {profile: {key: 'mephisto'}, capabilities: {create_destination: false, offer_drafts: false}};
  app.setApi(url => new Promise((resolve, reject) => requests.push({url, resolve, reject})));
  node('#ticket-list').innerHTML = '<button class="ticket-card">Cached list</button>';
  node('#tickets-next').disabled = false;
  return {app, window, node, requests};
}

const ticket = id => ({ticket_id: id, ticket_number: id, ticket_type: 'general', status: 'open',
  description: 'Task', title: 'Task', author_display_name: 'Creator',
  created_at: '2026-11-29T08:00:00Z', updated_at: '2026-11-29T08:00:00Z', conversation: []});
const page = {items: [ticket(7)], page: 1, page_size: 50, total: 70, has_next: true};
const tick = () => new Promise(resolve => setImmediate(resolve));

test('opening starts at top and Back immediately restores the cached list position', async () => {
  const {app, window, node, requests} = harness();
  window.scrollY = 760;
  const open = app.openTicket(7);
  requests[0].resolve(ticket(7)); await open;
  assert.equal(window.scrollY, 0);
  window.scrollY = 1800;
  app.goBack();
  assert.equal(window.scrollY, 760);
  assert.match(node('#ticket-list').innerHTML, /Cached list/);
  assert.doesNotMatch(node('#ticket-list').innerHTML, /Загрузка/);
  // The user may scroll while the background refresh is still pending.
  window.scrollY = 940;
  requests[1].resolve(page); await tick();
  assert.equal(window.scrollY, 940);
});

test('refreshing the same ticket keeps detail position and does not overwrite the saved list position', async () => {
  const {app, window, requests} = harness();
  window.scrollY = 420;
  const first = app.openTicket(7); requests[0].resolve(ticket(7)); await first;
  window.scrollY = 1150;
  const refresh = app.openTicket(7); requests[1].resolve(ticket(7)); await refresh;
  assert.equal(window.scrollY, 1150);
  app.goBack();
  assert.equal(window.scrollY, 420);
  requests[2].resolve(page); await tick();
});

test('the list position is captured at the click, before a delayed ticket response', async () => {
  const {app, window, requests} = harness();
  window.scrollY = 600;
  const open = app.openTicket(7);
  window.scrollY = 950;
  requests[0].resolve(ticket(7)); await open;
  window.scrollY = 1800;
  app.goBack();
  assert.equal(window.scrollY, 600);
  requests[1].resolve(page); await tick();
});

test('a late ticket response cannot reopen detail after navigation to another tab', async () => {
  const {app, window, requests} = harness();
  window.scrollY = 600;
  const open = app.openTicket(7);
  app.navigate('create');
  assert.equal(window.scrollY, 0);
  requests[0].resolve(ticket(7)); await open;
  assert.equal(app.state.page, 'create');
  assert.equal(app.state.currentTicket, null);
  assert.equal(window.scrollY, 0);
});

test('Back retains filters, search and page in the list request', async () => {
  const {app, window, requests} = harness();
  Object.assign(app.state, {scope: 'team', status: 'review', ticketPage: 2, ticketSearch: 'Offer'});
  window.scrollY = 880;
  const open = app.openTicket(7); requests[0].resolve(ticket(7)); await open;
  app.goBack();
  const params = new URL(requests[1].url, 'https://example.test').searchParams;
  assert.equal(params.get('scope'), 'team');
  assert.equal(params.get('status'), 'review');
  assert.equal(params.get('page'), '2');
  assert.equal(params.get('search'), 'Offer');
  assert.equal(window.scrollY, 880);
  requests[1].resolve({...page, page: 2, has_next: false}); await tick();
});

test('a failed background refresh keeps the list and its position, but a denial clears cached content', async () => {
  for (const status of [503, 403]) {
    const {app, window, node, requests} = harness();
    window.scrollY = 700;
    const open = app.openTicket(7); requests[0].resolve(ticket(7)); await open;
    app.goBack();
    requests[1].reject(Object.assign(new Error('Request failed'), {status})); await tick();
    if (status === 503) {
      assert.match(node('#ticket-list').innerHTML, /Cached list/);
      assert.equal(window.scrollY, 700);
      assert.equal(node('#tickets-next').disabled, false);
    } else {
      assert.doesNotMatch(node('#ticket-list').innerHTML, /Cached list/);
      assert.match(node('#ticket-list').innerHTML, /Request failed/);
    }
  }
});

test('when the list was refreshed while hidden, Back restores position after its rows return', async () => {
  const {app, window, node, requests} = harness();
  window.scrollY = 1100;
  const open = app.openTicket(7); requests[0].resolve(ticket(7)); await open;
  node('#ticket-list').innerHTML = '<div class="empty">Загрузка…</div>';
  app.goBack();
  window.scrollY = 0; // Browser clamps the short loading layout.
  requests[1].resolve(page); await tick();
  assert.equal(window.scrollY, 1100);
});
