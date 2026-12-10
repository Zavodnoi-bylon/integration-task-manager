const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');

function harness({native = true, nativeError = false, fallback = true} = {}) {
  const nodes = new Map(), notices = [], writes = [], temporary = [], focus = [], selections = [];
  let buttons = [], commands = 0, restoredRanges = 0;
  const node = selector => {
    if (!nodes.has(selector)) nodes.set(selector, {innerHTML: '', addEventListener() {}});
    return nodes.get(selector);
  };
  const active = {isConnected: true, selectionStart: 2, selectionEnd: 5, selectionDirection: 'forward',
    focus() {focus.push('composer');}, setSelectionRange(...range) {selections.push(range);}};
  const window = {scrollX: 20, scrollY: 700, navigator: {},
    scrollTo(x,y) {this.scrollX=x;this.scrollY=y;},
    getSelection() {return {rangeCount: 1, getRangeAt() {return {cloneRange() {return {saved: true};}};},
      removeAllRanges() {}, addRange(range) {assert.equal(range.saved,true);restoredRanges++;}};}};
  if (native) window.navigator.clipboard = {async writeText(value) {if (nativeError) throw new Error('permission denied');writes.push(value);}};
  const document = {activeElement: active, addEventListener() {}, querySelector: node,
    querySelectorAll(selector) {
      if (selector !== '[data-copy-destination]') return [];
      buttons = [...node('#ticket-detail').innerHTML.matchAll(/data-copy-destination="(\d+)" data-copy-field="(naming|url)"/g)]
        .map(match => ({dataset: {copyDestination: match[1], copyField: match[2]}, disabled:false,
          addEventListener(name, callback) {assert.equal(name,'click');this.click=callback;}}));
      return buttons;
    }, body: {append(element) {temporary.push(element);}},
    createElement(tag) {
      if (tag === 'div') return {textContent:'',get innerHTML() {return this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');}};
      assert.equal(tag,'textarea');
      return {value:'',setAttribute() {}, focus() {window.scrollY=999;},select() {},setSelectionRange(start,end) {assert.equal(start,0);assert.equal(end,this.value.length);},
        remove() {temporary.splice(temporary.indexOf(this),1);}};
    }, execCommand(command) {commands++;assert.equal(command,'copy');if (fallback) writes.push(temporary[0].value);return fallback;}};
  const context = {window, document, sessionStorage:{getItem() {return '';}}, URLSearchParams};
  let source = fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8');
  source = source.replace(/\}\)\(\);\s*$/, 'window.test={state,renderTicketDetail,copyDestinationField};window.setNotice=fn=>toast=fn;})();');
  vm.runInNewContext(source,context);window.setNotice(value => notices.push(value));
  const app=window.test;app.state.me={profile:{key:'kalisto'},capabilities:{}};
  const ticket={ticket_id:7,ticket_type:'destination',status:'completed',created_at:'2026-12-10T12:00:00Z',
    conversation:[],destination_results:[
      {naming:'Advertiser | Full product [Own] | BR | Slots | 15 $ | reg',url:'https://example.test/click?p=15&sub1={clickid}&sub2={веб}&extra=%2F%25#landing'},
      {naming:'Another | <script>alert(1)</script> | Wheel2',url:'https://example.test/second?a=1&b=2'},
    ]};
  app.renderTicketDetail(ticket);
  return {app,ticket,buttons,writes,notices,temporary,focus,selections,window,
    html:node('#ticket-detail').innerHTML,stats:()=>({commands,restoredRanges})};
}

test('each full naming and URL is a separate native button with escaped display text', () => {
  const h=harness();assert.equal(h.buttons.length,4);
  assert.equal((h.html.match(/type="button" class="destination-copy"/g)||[]).length,4);
  assert.match(h.html,/aria-label="Скопировать нейминг"/);
  assert.match(h.html,/&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.doesNotMatch(h.html,/<script>alert/);
});

test('copy uses the complete original naming and exact URL, never DOM fragments or labels', async () => {
  const h=harness();
  await h.buttons[0].click();await h.buttons[1].click();
  assert.deepEqual(h.writes,[h.ticket.destination_results[0].naming,h.ticket.destination_results[0].url]);
  assert.deepEqual(h.notices,['Нейминг скопирован','Ссылка скопирована']);
  assert.equal(h.stats().commands,0);
  assert.equal(h.buttons[0].disabled,false);
});

test('multiple landings copy only the selected destination field', async () => {
  const h=harness();await h.buttons[3].click();await h.buttons[2].click();
  assert.deepEqual(h.writes,[h.ticket.destination_results[1].url,h.ticket.destination_results[1].naming]);
});

for (const native of [false,true]) test(`WebView fallback preserves focus, selection and scroll (native=${native})`,async () => {
  const h=harness({native,nativeError:true});await h.buttons[1].click();
  assert.deepEqual(h.writes,[h.ticket.destination_results[0].url]);
  assert.equal(h.temporary.length,0);assert.equal(h.stats().commands,1);
  assert.deepEqual(h.focus,['composer']);assert.deepEqual(h.selections,[[2,5,'forward']]);
  assert.equal(h.window.scrollX,20);assert.equal(h.window.scrollY,700);
  assert.equal(h.stats().restoredRanges,1);assert.equal(h.notices[0],'Ссылка скопирована');
});

test('failure never reports success and always removes the temporary field',async () => {
  const h=harness({nativeError:true,fallback:false});await h.buttons[0].click();
  assert.equal(h.writes.length,0);assert.equal(h.temporary.length,0);assert.equal(h.buttons[0].disabled,false);
  assert.equal(h.notices.length,1);assert.match(h.notices[0],/^Не удалось скопировать/);
});

test('invalid destinations and disabled copy targets do not touch the clipboard',async () => {
  const h=harness();
  for (const dataset of [{copyDestination:'99',copyField:'url'},{copyDestination:'0',copyField:'__proto__'}, {copyDestination:'-1',copyField:'naming'}]) {
    await h.app.copyDestinationField({dataset},h.ticket);
  }
  h.buttons[0].disabled=true;await h.buttons[0].click();
  assert.equal(h.writes.length,0);assert.equal(h.notices.length,0);
});
