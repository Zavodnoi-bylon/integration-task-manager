const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const web = path.join(__dirname, '../src/dest_miniapp/web');
const html = fs.readFileSync(process.env.MINIAPP_HTML_TEST_PATH || path.join(web, 'index.html'), 'utf8');
const source = fs.readFileSync(path.join(web, 'assets/app.js'), 'utf8');

function harness(profile = 'kalisto') {
  const nodes = new Map(), radios = [];
  const attributes = tag => Object.fromEntries([...tag.matchAll(/([\w-]+)="([^"]*)"/g)].map(m => [m[1], m[2]]));
  for (const match of html.matchAll(/<([a-z][\w-]*)\b[^>]*>/gi)) {
    const tag = match[0], attrs = attributes(tag);
    if (!attrs.id && !attrs.for && !(match[1] === 'input' && attrs.type === 'radio')) continue;
    const classes = new Set((attrs.class || '').split(/\s+/));
    const element = {value: attrs.value || '', checked: /\schecked(?:\s|>)/.test(tag),
      disabled: false, required: /\srequired(?:\s|>)/.test(tag), name: attrs.name,
      classList: {toggle(name, force) {force ? classes.add(name) : classes.delete(name);},
        contains(name) {return classes.has(name);}, add(name) {classes.add(name);}},
      after() {}, append() {}};
    if (attrs.id) nodes.set('#' + attrs.id, element);
    if (attrs.for) nodes.set(`label[for='${attrs.for}']`, element);
    if (attrs.type === 'radio') radios.push(element);
  }
  function select(selector, all = false) {
    const radio = selector.match(/^input\[name='([^']+)'\](?::checked)?$/);
    const group = radio ? radios.filter(r => r.name === radio[1] && (!selector.endsWith(':checked') || r.checked)) : [];
    return all ? group : radio ? group[0] || null : nodes.get(selector) || null;
  }
  const window = {};
  const document = {addEventListener() {}, querySelector: selector => select(selector), querySelectorAll: selector => select(selector, true)};
  // Only external I/O and naming calculation are isolated; all relevant DOM
  // lookups use the actual shipped HTML and return null for absent elements.
  const expose = `syncAutoNaming = () => {}; loadAdvertisers = () => {}; loadDraftAdvertisers = () => {};
    window.test = {state, toggleCreateType, toggleDraftType, syncMephistoNaming};})();`;
  vm.runInNewContext(source.replace(/\}\)\(\);\s*$/, expose), {window, document, sessionStorage: {getItem() {return '';}}});
  const app = window.test;
  app.state.me = {profile: {key: profile}, capabilities: {create_destination: true}};
  return {app, node: selector => select(selector), choose(name, value) {
    radios.filter(r => r.name === name).forEach(r => r.checked = r.value === value);
  }};
}

test('Kalisto Destination opens its structured fields using the shipped HTML', () => {
  const h = harness();
  assert.equal(h.node('#does-not-exist'), null, 'missing elements must never be fabricated');
  h.choose('ticket-type', 'destination');
  h.app.toggleCreateType();
  assert.equal(h.node('#destination-fields').classList.contains('hidden'), false);
  assert.equal(h.node('#kalisto-destination-fields').classList.contains('hidden'), false);
  assert.equal(h.node('#ticket-body-field').classList.contains('hidden'), true);
  assert.equal(h.node('#ticket-body').required, false);
  assert.equal(h.node('#mephisto-offer-options').classList.contains('hidden'), true);
  assert.equal(h.node('#mephisto-no-rate').disabled, true);
  h.choose('ticket-type', 'general'); h.app.toggleCreateType();
  assert.equal(h.node('#destination-fields').classList.contains('hidden'), true);
  assert.equal(h.node('#ticket-body-field').classList.contains('hidden'), false);
  assert.equal(h.node('#ticket-body').required, true);
});

test('Kalisto saved Destination opens and ordinary drafts still switch back', () => {
  const h = harness(); h.app.state.currentDraft = {form_id: 'fixture'};
  h.choose('draft-ticket-type', 'destination'); h.app.toggleDraftType();
  assert.equal(h.node('#draft-destination-fields').classList.contains('hidden'), false);
  assert.equal(h.node('#draft-kalisto-destination-fields').classList.contains('hidden'), false);
  assert.equal(h.node('#draft-body').required, false);
  h.choose('draft-ticket-type', 'general'); h.app.toggleDraftType();
  assert.equal(h.node('#draft-destination-fields').classList.contains('hidden'), true);
  assert.equal(h.node('#draft-body').required, true);
});

test('Mephisto-only options stay available solely in its Destination forms', () => {
  const h = harness('mephisto');
  for (const [context, prefix, typeName] of [['create', 'mephisto', 'ticket-type'], ['draft', 'draft-mephisto', 'draft-ticket-type']]) {
    h.choose(typeName, 'destination'); h.app.syncMephistoNaming(context);
    assert.equal(h.node('#' + prefix + '-offer-options').classList.contains('hidden'), false);
    assert.equal(h.node('#' + prefix + '-no-rate').disabled, false);
    h.choose(typeName, 'general'); h.app.syncMephistoNaming(context);
    assert.equal(h.node('#' + prefix + '-offer-options').classList.contains('hidden'), true);
    assert.equal(h.node('#' + prefix + '-no-rate').disabled, true);
  }
});
