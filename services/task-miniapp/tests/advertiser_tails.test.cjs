const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const tail = '?visit_id={{aio.visit.uuid}}&x=%2F+{SUB1}&markup=<script>alert(1)</script>';
function harness(profile='mephisto', tools=true) {
  const nodes=new Map(), calls=[], copies=[], notices=[];
  const node=selector=>{
    if(!nodes.has(selector)) {
      const classes=new Set();
      nodes.set(selector,{value:'',textContent:'',innerHTML:'',disabled:false,
        classList:{add(c){classes.add(c);},remove(c){classes.delete(c);},toggle(c,yes){yes?classes.add(c):classes.delete(c);},contains(c){return classes.has(c);}}});
    }
    return nodes.get(selector);
  };
  const window={navigator:{clipboard:{async writeText(value){copies.push(value);}}}};
  const document={querySelector:node,querySelectorAll(){return[];},addEventListener(){},
    createElement(){return {textContent:'',get innerHTML(){return this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');}};}};
  const context={window,document,sessionStorage:{getItem(){return'';}},URLSearchParams,setTimeout,clearTimeout};
  let source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8');
  source=source.replace(/\}\)\(\);\s*$/, 'window.test={state,loadAdvertiserTails,loadAdvertiserTail,copyAdvertiserTail};window.setApi=fn=>api=fn;window.notice=fn=>toast=fn;})();');
  vm.runInNewContext(source,context);
  const app=window.test;app.state.me={profile:{key:profile},capabilities:{tools}};
  window.notice(v=>notices.push(v));
  const items=Array.from({length:134},(_,i)=>({key:'k'+i,name:i===102?'Reconnect':'Advertiser '+i}));
  let handle=async url=> {
    if(url.includes('/url-parameters'))return {key:url.split('/')[3],name:'Advertiser',url_parameters:tail};
    const p=Number(new URLSearchParams(url.split('?')[1]).get('page'));
    return {items:items.slice((p-1)*100,p*100),has_next:p===1};
  };
  window.setApi(async(url,options)=>{calls.push({url,options});return handle(url,options);});
  return {app,node,calls,copies,notices,items,setApi(fn){handle=fn;}};
}
test('full catalog search finds entries beyond first 100 without refresh or synthetic advertiser',async()=>{
  const h=harness();await h.app.loadAdvertiserTails();
  assert.equal(h.calls.length,2);assert.match(h.node('#advertiser-tails-select').innerHTML,/Reconnect/);
  assert.doesNotMatch(h.node('#advertiser-tails-select').innerHTML,/__new__|Новый рекламодатель/);
  h.node('#advertiser-tails-search').value='rec';await h.app.loadAdvertiserTails();
  assert.match(h.node('#advertiser-tails-select').innerHTML,/Reconnect/);
  assert.doesNotMatch(h.node('#advertiser-tails-select').innerHTML,/Advertiser 0/);
  assert.equal(h.calls.length,2);assert.ok(h.calls.every(c=>!c.url.includes('/refresh')&&!c.options?.method));
});
test('only Mephisto tools audience can request or copy tails',async()=>{
  for(const [profile,tools] of [['kalisto',true],['mephisto',false]]){
    const h=harness(profile,tools);await h.app.loadAdvertiserTails();await h.app.loadAdvertiserTail();await h.app.copyAdvertiserTail();
    assert.equal(h.calls.length,0);assert.equal(h.copies.length,0);
  }
});
test('tail copies exact complete source and is displayed with textContent',async()=>{
  const h=harness();h.node('#advertiser-tails-select').value='k1';await h.app.loadAdvertiserTail();
  assert.equal(h.node('#advertiser-tail-copy').textContent,tail);assert.equal(h.node('#advertiser-tail-copy').innerHTML,'');
  assert.equal(h.node('#advertiser-tail-copy').classList.contains('hidden'),false);
  await h.app.copyAdvertiserTail();assert.deepEqual(h.copies,[tail]);assert.deepEqual(h.notices,['Параметры скопированы']);
});
test('switching advertisers clears old data and stale responses cannot win',async()=>{
  const h=harness();let release;const wait=new Promise(r=>release=r);
  h.setApi(async url=>{const key=url.split('/')[3];if(key==='old')await wait;return {key,name:key,url_parameters:'?key='+key};});
  h.node('#advertiser-tails-select').value='old';const pending=h.app.loadAdvertiserTail();
  assert.equal(h.node('#advertiser-tail-status').textContent,'Загрузка…');
  h.node('#advertiser-tails-select').value='new';await h.app.loadAdvertiserTail();release();await pending;
  assert.equal(h.node('#advertiser-tail-copy').textContent,'?key=new');await h.app.copyAdvertiserTail();assert.deepEqual(h.copies,['?key=new']);
});
test('empty, missing, loading and error states never expose the previous tail; retry recovers',async()=>{
  const h=harness();h.node('#advertiser-tails-select').value='k1';await h.app.loadAdvertiserTail();
  h.setApi(async()=>({key:'k1',url_parameters:''}));await h.app.loadAdvertiserTail();
  assert.equal(h.node('#advertiser-tail-status').textContent,'Параметры не заданы.');await h.app.copyAdvertiserTail();assert.equal(h.copies.length,0);
  h.setApi(async()=>{throw new Error('Недоступно');});await h.app.loadAdvertiserTail();
  assert.equal(h.node('#advertiser-tail-status').textContent,'Недоступно');assert.equal(h.node('#advertiser-tails-retry').classList.contains('hidden'),false);
  assert.equal(h.node('#advertiser-tail-copy').textContent,'');await h.app.copyAdvertiserTail();assert.equal(h.copies.length,0);
  await h.app.loadAdvertiserTails();assert.equal(h.node('#advertiser-tails-select').disabled,true);
  h.setApi(async url=>url.includes('/url-parameters')?{key:'k1',url_parameters:tail}:{items:[{key:'k1',name:'One'}],has_next:false});
  await h.app.loadAdvertiserTails();assert.equal(h.node('#advertiser-tails-select').disabled,false);assert.equal(h.node('#advertiser-tail-copy').textContent,tail);
});
test('search hides old selection and out-of-order searches keep latest results',async()=>{
  const h=harness();await h.app.loadAdvertiserTails();h.node('#advertiser-tails-select').value='k1';await h.app.loadAdvertiserTail();
  h.node('#advertiser-tails-search').value='Reconnect';await h.app.loadAdvertiserTails();
  assert.equal(h.node('#advertiser-tails-select').value,'');assert.equal(h.node('#advertiser-tail-copy').textContent,'');
  h.node('#advertiser-tails-search').value='not found';await h.app.loadAdvertiserTails();
  assert.equal(h.node('#advertiser-tail-status').textContent,'Рекламодатели не найдены.');
});
test('block follows Postbacks and precedes help, hidden initially, with no manual refresh',()=>{
  const html=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/index.html'),'utf8');
  assert.ok(html.indexOf('id="postback-list"')<html.indexOf('id="advertiser-tails-panel"'));
  assert.ok(html.indexOf('id="advertiser-tails-panel"')<html.indexOf('id="help-content"'));
  const block=html.slice(html.indexOf('id="advertiser-tails-panel"'),html.indexOf('id="help-content"'));
  assert.doesNotMatch(block,/advertiser-refresh|Обновить список/);assert.match(block,/type="button" aria-label="Скопировать параметры рекламодателя"/);
});
