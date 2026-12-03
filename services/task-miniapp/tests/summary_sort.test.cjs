const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');

function harness() {
  const nodes = new Map(), calls = [], buttons = ['created_at', 'reg_sum', 'ftd_sum'].map(field => ({
    dataset: {summarySort: field}, textContent: field, attrs: {},
    setAttribute(k,v) { this.attrs[k]=v; },
    parentElement: {attrs: {}, setAttribute(k,v) {this.attrs[k]=v;}}
  }));
  function node(selector) {
    if (!nodes.has(selector)) nodes.set(selector, {value: '', textContent: '', innerHTML: '', disabled: false,
      classList: {hidden: false, toggle(name, value) {this[name]=value;}}});
    return nodes.get(selector);
  }
  const context = {window: {}, document: {addEventListener() {}, querySelector: node,
    querySelectorAll: selector => selector === '[data-summary-sort]' ? buttons : [],
    createElement() {return {textContent: '', get innerHTML() {return this.textContent;}};}},
    sessionStorage: {getItem() {return '';}}, URLSearchParams, Intl, Date, setTimeout() {}, clearTimeout() {}};
  const source = fs.readFileSync(path.join(__dirname, '../src/dest_miniapp/web/assets/app.js'), 'utf8')
    .replace(/\}\)\(\);\s*$/, 'window.check={state,selectSummarySort,loadSummary,setApi:fn=>api=fn};})();');
  vm.runInNewContext(source, context);
  const app=context.window.check;
  app.state.me={capabilities: {analytics_compact: true}};
  app.state.summaryPeriod='custom';
  node('#summary-date-from').value='2026-12-01'; node('#summary-date-to').value='2026-12-03';
  node('#summary-status').value='all';
  const summary={period: {from: '2026-12-01', to: '2026-12-03'}, available_filters: {advertisers: []},
    metrics: {created: 51, launched: 51, not_launched: 0, reg_sum: 1275, ftd_sum: 1275}, coverage: {}, empty: false};
  const rows=Array.from({length: 51}, (_,i) => ({destination_id: String(i+1).padStart(6,'0'),
    destination: 'Dest '+(i+1), created_date: '2026-12-02', reg_sum: i, ftd_sum: 50-i, launched: i>0}));
  function answer(url) {
    const p=new URLSearchParams(url.split('?')[1]);
    if (url.includes('/summary?')) return summary;
    const sorted=[...rows].sort((a,b) => (a[p.get('sort')]-b[p.get('sort')]) * (p.get('direction')==='desc'?-1:1));
    const page=Number(p.get('page'));
    return {rows: sorted.slice((page-1)*50,page*50), total: 51, page_size: 50, page, has_more: page===1};
  }
  let handler=async url=>answer(url);
  app.setApi(async url=>{calls.push(url); return handler(url);});
  return {app,node,calls,buttons,answer,setHandler(fn) {handler=fn;}, listParams() {
    return calls.filter(url=>url.includes('/destinations?')).map(url=>new URLSearchParams(url.split('?')[1]));
  }};
}

test('REG sorts the entire paginated result and toggles numeric direction', async () => {
  const {app,node,listParams}=harness();
  app.state.summaryPage=2;
  await app.selectSummarySort('reg_sum');
  assert.equal(app.state.summaryPage,1);
  assert.equal(app.state.summaryRows.rows[0].destination_id,'000051');
  assert.match(node('#summary-destination-list').innerHTML,/000051/);
  assert.equal(listParams()[0].get('sort'),'reg_sum'); assert.equal(listParams()[0].get('direction'),'desc');
  await app.selectSummarySort('reg_sum');
  assert.equal(app.state.summaryRows.rows[0].reg_sum,0);
  assert.equal(listParams()[1].get('direction'),'asc');
  await app.selectSummarySort('reg_sum');
  assert.equal(listParams()[2].get('direction'),'desc');
});

test('date toggles the current default; a different column starts descending', async () => {
  const {app,listParams,buttons}=harness();
  await app.selectSummarySort('created_at');
  assert.equal(listParams()[0].get('direction'),'asc');
  await app.selectSummarySort('ftd_sum');
  assert.equal(app.state.summaryRows.rows[0].ftd_sum,50);
  assert.equal(listParams()[1].get('sort'),'ftd_sum'); assert.equal(listParams()[1].get('direction'),'desc');
  assert.equal(buttons[2].parentElement.attrs['aria-sort'],'descending');
  assert.equal(buttons[0].parentElement.attrs['aria-sort'],'none');
  assert.match(buttons[2].attrs['aria-label'],/возрастанию/);
});

test('filters and chosen sorting survive pagination', async () => {
  const {app,node,listParams}=harness();
  node('#summary-advertiser').value='Advertiser & Co'; node('#summary-status').value='with_ftd';
  await app.selectSummarySort('reg_sum');
  app.state.summaryPage=2; await app.loadSummary();
  for (const p of listParams()) {
    assert.equal(p.get('from'),'2026-12-01'); assert.equal(p.get('to'),'2026-12-03');
    assert.equal(p.get('advertisers'),'Advertiser & Co'); assert.equal(p.get('status'),'with_ftd');
    assert.equal(p.get('sort'),'reg_sum'); assert.equal(p.get('direction'),'desc');
  }
  assert.equal(listParams()[1].get('page'),'2');
  assert.equal(app.state.summaryRows.rows.length,1);
});

test('a slower previous sorting response cannot replace the latest choice', async () => {
  const {app,answer,setHandler}=harness(); let release;
  const wait=new Promise(resolve=>release=resolve);
  setHandler(async url=>{if(url.includes('sort=reg_sum')) await wait; return answer(url);});
  const older=app.selectSummarySort('reg_sum');
  await app.selectSummarySort('ftd_sum');
  release(); await older;
  assert.equal(app.state.summarySort,'ftd_sum');
  assert.equal(app.state.summaryRows.rows[0].ftd_sum,50);
});

test('failed sorting shows an error and retry preserves the requested order', async () => {
  const {app,node,setHandler,answer,listParams}=harness();
  setHandler(async()=>{throw new Error('Offline');});
  await app.selectSummarySort('reg_sum');
  assert.equal(node('#summary-error').classList.hidden,false);
  assert.equal(node('#summary-loading').classList.hidden,true);
  assert.equal(node('#summary-error-message').textContent,'Offline');
  setHandler(async url=>answer(url)); await app.loadSummary();
  assert.equal(listParams()[1].get('sort'),'reg_sum');
  assert.equal(listParams()[1].get('direction'),'desc');
  assert.equal(node('#summary-content').classList.hidden,false);
});

test('invalid columns and users without analytics do not issue requests', async () => {
  const {app,calls}=harness();
  await app.selectSummarySort('destination_id');
  app.state.me.capabilities.analytics_compact=false;
  await app.selectSummarySort('reg_sum');
  assert.equal(calls.length,0); assert.equal(app.state.summarySort,'created_at');
});
