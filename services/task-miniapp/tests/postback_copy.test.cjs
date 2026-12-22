const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function harness(template) {
  const requests = [], writes = [], notices = [], handlers = [];
  const window = {navigator: {clipboard: {async writeText(value) { writes.push(value); }}}};
  const document = {
    addEventListener() {}, body: {append() {}}, execCommand() {return false;},
    createElement(tag) {
      assert.equal(tag, 'textarea');
      return {setAttribute() {}, focus() {}, select() {}, setSelectionRange() {}, remove() {}};
    },
  };
  const body = {textContent: ''};
  const target = {
    hidden: true,
    querySelector(selector) { assert.equal(selector, '.template-body'); return body; },
    addEventListener(event, fn) { assert.equal(event, 'click'); handlers.push(fn); },
    classList: {toggle() { target.hidden = !target.hidden; return target.hidden; }},
  };
  const header = {
    dataset: {postback: 'the_raw'}, parentElement: {querySelector: () => target},
    setAttribute(key, value) { this[key] = value; },
  };
  const js = fs.readFileSync(path.join(__dirname, '../src/dest_miniapp/web/assets/app.js'), 'utf8');
  vm.runInNewContext(js.replace(/\}\)\(\);\s*$/, 'window.setup=(get,notify)=>{api=get;toast=notify;return showPostback;};})();'), {
    window, document, sessionStorage: {getItem() {return ''; }}, setTimeout, clearTimeout, URLSearchParams,
  });
  const show = window.setup(async url => { requests.push(url); return {template}; }, msg => notices.push(msg));
  return {open: () => show(header), click: () => Promise.all(handlers.map(fn => fn())),
    target, body, writes, requests, notices, header, window, handlers};
}

const template = 'Коллеги, привет!\n\n1. REG\nhttps://example.test/reg?visit_uuid={click_id}&unique={{transaction.id}}' +
  '\n\n2. DEP\nhttps://example.test/dep?amount={deposit}&x=%26+%2F#end\n\n' +
  'Важно!\n- Замените макросы.\nПосле настройки напишите нам.';

test('one click copies the entire original message including greeting, URLs and closing instructions', async () => {
  const h = harness(template);
  await h.open();
  assert.equal(h.body.textContent, template);
  assert.deepEqual(h.writes, []);
  h.body.textContent = 'Скопировать всё сообщение\nvisually wrapped text';
  await h.click();
  assert.deepEqual(h.writes, [template]);
  assert.deepEqual(h.notices, ['Сообщение скопировано']);
  assert.deepEqual(h.requests, ['/api/postbacks/the_raw']);
});

test('preserves exact whitespace and literal markup, even after reopening', async () => {
  const text = '  Привет!\r\n\r\n  <script>ignored</script>\r\n\r\n' + template + '  \r\n';
  const h = harness(text);
  await Promise.all([h.open(), h.open()]);
  assert.equal(h.header['aria-expanded'], 'true');
  assert.equal(h.body.textContent, text);
  await h.open();
  assert.equal(h.header['aria-expanded'], 'false');
  await h.open();
  assert.equal(h.target.hidden, false);
  assert.equal(h.requests.length, 1);
  assert.equal(h.handlers.length, 1);
  await h.click();
  assert.deepEqual(h.writes, [text]);
});

test('an empty template never overwrites the clipboard', async () => {
  const h = harness('  \n');
  await h.open();
  assert.equal(h.target.hidden, true);
  assert.equal(h.header.disabled, false);
  assert.equal(h.handlers.length, 0);
  assert.deepEqual(h.notices, ['Шаблон пуст.']);
});

test('copy failure allows retrying the entire message', async () => {
  const h = harness(template);
  await h.open();
  const clipboard = h.window.navigator.clipboard;
  h.window.navigator.clipboard = undefined;
  await h.click();
  assert.match(h.notices[0], /^Не удалось скопировать/);
  assert.equal(h.target.disabled, false);
  h.window.navigator.clipboard = clipboard;
  await h.click();
  assert.deepEqual(h.writes, [template]);
});
