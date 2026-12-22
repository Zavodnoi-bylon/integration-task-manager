const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function harness(template) {
  const requests = [], writes = [], notices = [];
  const window = {navigator: {clipboard: {async writeText(value) { writes.push(value); }}}};
  const document = {
    addEventListener() {}, body: {append() {}}, execCommand() {return false;},
    createElement(tag) {
      if (tag === 'textarea') return {setAttribute() {}, focus() {}, select() {}, setSelectionRange() {}, remove() {}};
      assert.equal(tag, 'button');
      return {
        setAttribute(key, value) { this[key] = value; },
        addEventListener(event, fn) { assert.equal(event, 'click'); this.click = fn; },
      };
    },
  };
  const target = {
    hidden: true, children: [],
    get textContent() { return this.children.map(c => typeof c === 'string' ? c : c.textContent).join(''); },
    replaceChildren(...children) { this.children = children; },
    classList: {
      remove() { target.hidden = false; },
      toggle() { target.hidden = !target.hidden; },
    },
  };
  const header = {dataset: {postback: 'the_raw'}, parentElement: {querySelector: () => target}};
  const js = fs.readFileSync(path.join(__dirname, '../src/dest_miniapp/web/assets/app.js'), 'utf8');
  vm.runInNewContext(js.replace(/\}\)\(\);\s*$/, 'window.setup=(get,notify)=>{api=get;toast=notify;return showPostback;};})();'), {
    window, document, sessionStorage: {getItem() {return ''; }}, setTimeout, clearTimeout, URLSearchParams,
  });
  const show = window.setup(async url => { requests.push(url); return {template}; }, msg => notices.push(msg));
  return {open: () => show(header), target, writes, requests, notices, header, window,
    buttons: () => target.children.filter(c => typeof c !== 'string')};
}

const reg = 'https://example.test/reg?visit_uuid={click_id}&unique={{transaction.id}}';
const dep = 'https://example.test/dep?amount={deposit}&x=%26+%2F#end';

test('one separate copy button per URL, preserving the full template and literal macros', async () => {
  const text = 'REG\n\n' + reg + '\n\nDEP\n\n' + dep + '\n\n<script>ignored</script>';
  const h = harness(text);
  await h.open();
  assert.equal(h.target.textContent, text);
  assert.equal(h.buttons().length, 2);
  const [first, second] = h.buttons();
  assert.equal(first.type, 'button');
  assert.equal(first['aria-label'], 'Скопировать постбэк REG');
  first.textContent = 'wrapped display';
  await second.click();
  await first.click();
  assert.deepEqual(h.writes, [dep, reg]);
  assert.deepEqual(h.notices, ['Постбэк скопирован', 'Постбэк скопирован']);
  assert.deepEqual(h.requests, ['/api/postbacks/the_raw']);
});

test('instructions stay inert, whitespace is not copied and reopening keeps one handler', async () => {
  const h = harness('Справка https://example.test/more\r\n\r\n  ' + reg + '  \r\njavascript:noop');
  await Promise.all([h.open(), h.open()]);
  assert.equal(h.buttons().length, 1);
  await h.open();
  assert.equal(h.target.hidden, true);
  await h.open();
  assert.equal(h.target.hidden, false);
  assert.equal(h.requests.length, 1);
  await h.buttons()[0].click();
  assert.deepEqual(h.writes, [reg]);
});

test('copy failure is reported and a retry remains possible', async () => {
  const h = harness(reg);
  await h.open();
  const button = h.buttons()[0];
  const clipboard = h.window.navigator.clipboard;
  h.window.navigator.clipboard = undefined;
  await button.click();
  assert.match(h.notices[0], /^Не удалось скопировать/);
  assert.equal(button.disabled, false);
  h.window.navigator.clipboard = clipboard;
  await button.click();
  assert.deepEqual(h.writes, [reg]);
});
