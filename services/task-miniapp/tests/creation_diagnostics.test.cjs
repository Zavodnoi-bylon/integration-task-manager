const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const escape=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const js=name=>fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets',name),'utf8');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function nodes(){
 const items=new Map();
 const node=s=>{
  if(!items.has(s))items.set(s,{value:'',checked:true,innerHTML:'',textContent:'',open:false,handlers:{},
   addEventListener(e,fn){this.handlers[e]=fn},querySelectorAll(){return []},replaceChildren(){this.innerHTML=''},
   showModal(){this.open=true},close(){this.open=false;this.handlers.close?.()}});
  return items.get(s);
 };
 return node;
}
test('rate warning offers include / explicit omit / cancel for new and restored draft without losing fields',async()=>{
 for(const context of ['create','draft'])for(const choice of ['include','omit','cancel']){
  const node=nodes(),calls=[];
  const window={CreationDiagnostics:{confirmRate:async values=>{assert.deepEqual([...values],['18$']);return choice}}};
  const document={addEventListener(){},querySelector:node,querySelectorAll(){return []}};
  const source=js('app.js').replace(/\}\)\(\);\s*$/,'window.test={submitWithRateGuard,setApi:fn=>api=fn};})();');
  vm.runInNewContext(source,{window,document,sessionStorage:{getItem(){return ''}},URLSearchParams});
  window.test.setApi(async(url,options)=>{
   calls.push(JSON.parse(JSON.stringify(options.body)));
   if(calls.length===1)throw Object.assign(new Error('confirm'),{code:'rate_confirmation_required',rateCandidates:['18$']});
   return {ticket_id:42};
  });
  const payload={body:'Exact offer',mephisto_naming:{no_rate:true,multigeo:true},form_state:{no_rate:true,body:'Exact offer'}};
  const result=await window.test.submitWithRateGuard('/api/drafts/7/submit',payload,context);
  assert.equal(calls.length,choice==='cancel'?1:2);
  assert.equal(payload.body,'Exact offer');assert.equal(payload.mephisto_naming.multigeo,true);
  if(choice==='include'){
   assert.equal(payload.mephisto_naming.no_rate,false);assert.equal(payload.form_state.no_rate,false);
   assert.equal(node(context==='draft'?'#draft-mephisto-no-rate':'#mephisto-no-rate').checked,false);
  }else if(choice==='omit'){
   assert.equal(payload.rate_omission_confirmed,true);assert.equal(payload.form_state.rate_omission_confirmed,true);
  }else{assert.equal(result,null);assert.equal(payload.mephisto_naming.no_rate,true);}
 }
});
test('settings render selected toggles with defaults and escape every value',()=>{
 const window={};vm.runInNewContext(js('creation-diagnostics.js'),{window,document:{}});
 const markup=window.CreationDiagnostics.settingsMarkup('mephisto',{form:{source_choice:'ASO',no_rate:false,multigeo:false},mephisto_naming:{source:'<script>',source_override:true,approach:'Slots',no_rate:true,multigeo:true}},escape);
 assert.match(markup,/Без ставки<\/dt><dd>Да/);assert.match(markup,/Мультигео<\/dt><dd>Да/);
 assert.match(markup,/Источник выбран вручную<\/dt><dd>Да/);assert.match(markup,/ASO/);
 assert.match(markup,/&lt;script&gt;/);assert.doesNotMatch(markup,/<script>/);
});
test('owner list includes both bots, handles empty/error/retry and Back closes',async()=>{
 const node=nodes(),window={},calls=[];let fail=false;
 vm.runInNewContext(js('creation-diagnostics.js'),{window,document:{querySelector:node},URLSearchParams});
 node('#inspection-status').value='draft';
 const inspector=window.CreationDiagnostics.create({escapeHtml:escape,formatDate:()=>'',api:async url=>{
  calls.push(url);if(fail)throw new Error('<secret>');return {items:[],total:0,page:1,page_size:30,has_next:false};
 }});
 inspector.open();assert.match(node('#inspection-content').innerHTML,/Загрузка/);await tick();
 assert.match(node('#inspection-content').innerHTML,/Черновиков по этим условиям нет/);
 assert.doesNotMatch(calls[0],/profile=/);inspector.back();assert.equal(node('#draft-inspection-dialog').open,false);
 fail=true;inspector.open();await tick();assert.match(node('#inspection-content').innerHTML,/&lt;secret&gt;/);
 fail=false;node('#inspection-retry').handlers.click();await tick();assert.match(node('#inspection-content').innerHTML,/Черновиков/);
});
test('a closed inspector ignores a late response',async()=>{
 const node=nodes(),window={};let resolve;
 vm.runInNewContext(js('creation-diagnostics.js'),{window,document:{querySelector:node},URLSearchParams});
 const inspector=window.CreationDiagnostics.create({escapeHtml:escape,formatDate:()=>'',api:()=>new Promise(r=>resolve=r)});
 inspector.open();inspector.back();resolve({items:[],total:0,page:1,page_size:30,has_next:false});await tick();
 assert.equal(node('#inspection-content').innerHTML,'');
});

test('GEO warning preserves new and restored forms on every choice',async()=>{
 for(const context of ['create','draft'])for(const choice of ['include','omit','cancel']){
  const node=nodes(),calls=[];
  const window={CreationDiagnostics:{confirmGeo:async values=>{assert.deepEqual([...values],['IN','BR']);return choice}}};
  const document={addEventListener(){},querySelector:node,querySelectorAll(){return []}};
  vm.runInNewContext(js('app.js').replace(/\}\)\(\);\s*$/,'window.test={submitWithRateGuard,setApi:fn=>api=fn};})();'),{window,document,sessionStorage:{getItem(){return ''}},URLSearchParams});
  window.test.setApi(async(url,options)=>{calls.push(JSON.parse(JSON.stringify(options.body)));if(calls.length===1)throw Object.assign(new Error('confirm'),{code:'multigeo_confirmation_required',geoCandidates:['IN','BR']});return {ticket_id:42};});
  const payload={body:'Exact offer',mephisto_naming:{no_rate:true,multigeo:true},form_state:{multigeo:true,body:'Exact offer'}};
  const result=await window.test.submitWithRateGuard('/api/drafts/7/submit',payload,context);
  assert.equal(calls.length,choice==='cancel'?1:2);assert.equal(payload.body,'Exact offer');assert.equal(payload.mephisto_naming.no_rate,true);
  if(choice==='include'){assert.equal(payload.mephisto_naming.multigeo,false);assert.equal(payload.form_state.multigeo,false);assert.equal(node(context==='draft'?'#draft-mephisto-multigeo':'#mephisto-multigeo').checked,false);}
  else if(choice==='omit'){assert.equal(payload.multigeo_confirmed,true);assert.equal(payload.form_state.multigeo_confirmed,true);}
  else{assert.equal(result,null);assert.equal(payload.mephisto_naming.multigeo,true);}
 }
});
test('rate and GEO conflicts are handled separately in one bounded submission flow',async()=>{
 for(const choice of ['include','omit']){
  const node=nodes(),calls=[],warnings=[];
  const window={CreationDiagnostics:{confirmRate:async()=>{warnings.push('rate');return choice},confirmGeo:async()=>{warnings.push('geo');return choice}}};
  const document={addEventListener(){},querySelector:node,querySelectorAll(){return []}};
  vm.runInNewContext(js('app.js').replace(/\}\)\(\);\s*$/,'window.test={submitWithRateGuard,setApi:fn=>api=fn};})();'),{window,document,sessionStorage:{getItem(){return ''}},URLSearchParams});
  window.test.setApi(async(url,options)=>{calls.push(JSON.parse(JSON.stringify(options.body)));if(calls.length<3)throw Object.assign(new Error('confirm'),{code:calls.length===1?'rate_confirmation_required':'multigeo_confirmation_required'});return {ticket_id:42};});
  const payload={body:'Exact offer',mephisto_naming:{no_rate:true,multigeo:true},form_state:{no_rate:true,multigeo:true}};
  assert.equal((await window.test.submitWithRateGuard('/api/drafts/7/submit',payload,'create')).ticket_id,42);
  assert.deepEqual(warnings,['rate','geo']);assert.equal(calls.length,3);
  assert.equal(payload.mephisto_naming.no_rate,choice==='omit');assert.equal(payload.mephisto_naming.multigeo,choice==='omit');
 }
});
test('a repeated confirmation error stops instead of creating an endless retry loop',async()=>{
 const node=nodes(),window={CreationDiagnostics:{confirmGeo:async()=> 'omit'}};let calls=0;
 const document={addEventListener(){},querySelector:node,querySelectorAll(){return []}};
 vm.runInNewContext(js('app.js').replace(/\}\)\(\);\s*$/,'window.test={submitWithRateGuard,setApi:fn=>api=fn};})();'),{window,document,sessionStorage:{getItem(){return ''}},URLSearchParams});
 window.test.setApi(async()=>{calls++;throw Object.assign(new Error('still rejected'),{code:'multigeo_confirmation_required'});});
 await assert.rejects(window.test.submitWithRateGuard('/api/drafts/7/submit',{mephisto_naming:{multigeo:true}},'draft'),/still rejected/);
 assert.equal(calls,2);
});
