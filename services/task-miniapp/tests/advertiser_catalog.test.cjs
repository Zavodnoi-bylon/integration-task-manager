const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
function harness(){
 const nodes=new Map(),calls=[];
 const node=s=>{if(!nodes.has(s))nodes.set(s,{value:'',textContent:'',disabled:false,classList:{add(){},remove(){}},_html:'',get innerHTML(){return this._html},set innerHTML(v){this._html=v;this.options=[...v.matchAll(/<option value="([^"]*)"/g)].map(m=>({value:m[1]}));},options:[]});return nodes.get(s)};
 const window={};const ctx={window,document:{addEventListener(){},querySelector:node,querySelectorAll(){return []},createElement(){return {textContent:'',get innerHTML(){return this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')}}}},sessionStorage:{getItem(){return ''}},URLSearchParams,setTimeout(){return 0},clearTimeout(){}};
 const source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8').replace(/\}\)\(\);\s*$/,'window.check={state,loadAdvertisers,loadDraftAdvertisers,invalidateAdvertiserCatalog,refreshAdvertisers,setApi:fn=>api=fn};})();');
 vm.runInNewContext(source,ctx);const app=window.check;app.state.me={profile:{key:'mephisto'},capabilities:{}};
 const items=Array.from({length:134},(_,i)=>({key:'k'+i,name:i===102?'Reconnect':'Advertiser '+String(i).padStart(3,'0')}));
 function setApi(override){app.setApi(async(url,options)=>{calls.push(url);if(override)return override(url,options);const p=Number(new URLSearchParams(url.split('?')[1]).get('page'));return {items:items.slice((p-1)*100,p*100),total:134,page:p,page_size:100,has_next:p===1};});}
 setApi();return {app,node,calls,items,setApi};
}
for(const draft of [false,true]){
 const label=draft?'draft':'create',selector=draft?'#draft-advertiser-search':'#advertiser-search',select=draft?'#draft-advertiser-select':'#advertiser-select';
 const load=app=>draft?app.loadDraftAdvertisers(true):app.loadAdvertisers(true);
 const entries=app=>draft?app.state.draftAdvertisers:app.state.advertisers;
 test(label+': full list includes advertiser 103 and no second page is lost',async()=>{
  const {app,node,calls}=harness();await load(app);
  assert.equal(calls.length,2);assert.match(calls[1],/page=2/);assert.equal(entries(app).length,134);assert.match(node(select).innerHTML,/Reconnect/);
  assert.ok(node(select).innerHTML.indexOf('+ Новый рекламодатель')<node(select).innerHTML.indexOf('Advertiser 000'));
 });
 test(label+': searching and clearing search retain all matches without repeated requests',async()=>{
  const {app,node,calls}=harness();await load(app);node(selector).value='Rec';await load(app);
  assert.equal(entries(app).length,1);assert.equal(entries(app)[0].name,'Reconnect');
  node(selector).value='Advertiser';await load(app);assert.equal(entries(app).length,133);
  node(selector).value='';await load(app);assert.equal(entries(app).length,134);assert.equal(calls.length,2);
 });
 test(label+': search typed during initial load wins over the old response',async()=>{
  const {app,node,setApi}=harness();let release;const waiting=new Promise(r=>release=r);
  setApi(async()=>{await waiting;return {items:[{key:'r',name:'Reconnect'},{key:'s',name:'Sparta'}],has_next:false};});
  const old=load(app);node(selector).value='Rec';const current=load(app);release();await Promise.all([old,current]);
  assert.equal(entries(app).length,1);assert.equal(entries(app)[0].name,'Reconnect');
 });
 test(label+': a failed second page never replaces the last complete list',async()=>{
  const {app,node,setApi}=harness();await load(app);app.invalidateAdvertiserCatalog();
  setApi(async(url)=>{if(url.includes('page=2'))throw new Error('Offline');return {items:[{key:'partial',name:'Partial'}],has_next:true};});
  await load(app);assert.equal(entries(app).length,134);assert.match(node(select).innerHTML,/Reconnect/);assert.doesNotMatch(node(select).innerHTML,/Partial/);assert.equal(node('#toast').textContent,'Offline');
 });
 test(label+': successful manual refresh invalidates cache and reloads all pages',async()=>{
  const {app,node,items,setApi}=harness();await load(app);
  const updated=[...items,{key:'new',name:'New advertiser'}];let refreshes=0;
  setApi(async(url,options)=>{if(url==='/api/advertisers/refresh'){assert.equal(options.method,'POST');refreshes++;return {status:'succeeded'};}const page=Number(new URLSearchParams(url.split('?')[1]).get('page'));return {items:updated.slice((page-1)*100,page*100),has_next:page===1};});
  await app.refreshAdvertisers(draft?'draft':'create');
  assert.equal(refreshes,1);assert.equal(entries(app).length,135);assert.match(node(select).innerHTML,/Reconnect/);assert.match(node(select).innerHTML,/New advertiser/);assert.equal(app.state.advertiserRefreshRunning,false);
 });
 test(label+': selection made during a reload is retained',async()=>{
  const {app,node,items,setApi}=harness();await load(app);node(select).value='k0';app.invalidateAdvertiserCatalog();let release;const waiting=new Promise(r=>release=r);
  setApi(async(url)=>{await waiting;const page=Number(new URLSearchParams(url.split('?')[1]).get('page'));return {items:items.slice((page-1)*100,page*100),has_next:page===1};});
  const pending=load(app);node(select).value='k102';release();await pending;assert.equal(node(select).value,'k102');
 });
}
test('create and draft share one complete in-flight catalog, not separate page requests',async()=>{
 const {app,calls}=harness();await Promise.all([app.loadAdvertisers(),app.loadDraftAdvertisers()]);assert.equal(calls.length,2);assert.equal(app.state.advertisers.length,134);assert.equal(app.state.draftAdvertisers.length,134);
});
test('invalidating while a request is pending prevents old data from winning',async()=>{
 const {app,node,setApi}=harness();let release;let index=0;const waiting=new Promise(r=>release=r);
 setApi(async()=>{index+=1;if(index===1){await waiting;return {items:[{key:'old',name:'Old'}],has_next:false};}return {items:[{key:'r',name:'Reconnect'}],has_next:false};});
 const old=app.loadAdvertisers();app.invalidateAdvertiserCatalog();await app.loadAdvertisers();release();await old;
 assert.equal(app.state.advertisers[0].name,'Reconnect');node('#advertiser-search').value='';await app.loadAdvertisers();assert.equal(app.state.advertisers[0].name,'Reconnect');assert.equal(index,2);
});
