const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');

function harness() {
  const nodes=new Map(),groups=new Map();
  let type='destination';
  const node=s=>{
    if(!nodes.has(s)){
      const hidden=new Set();
      nodes.set(s,{querySelectorAll(){return []},value:'',disabled:false,required:false,textContent:'',classList:{toggle(k,v){v?hidden.add(k):hidden.delete(k)},contains(k){return hidden.has(k)}}});
    }
    return nodes.get(s);
  };
  for(const prefix of ['mephisto','draft-mephisto'])for(const [field,values]of [['source',['FB','ASO','custom']],['approach',['Slots','Crash','custom']]])groups.set(`${prefix}-${field}-choice`,values.map((value,i)=>({value,checked:i===0,disabled:true})));
  const document={addEventListener(){},querySelector(s){
    const group=s.match(/input\[name='([^']+)'\]:checked/);
    if(group){if(groups.has(group[1]))return groups.get(group[1]).find(r=>r.checked);return {value:type};}
    return node(s);
  },querySelectorAll(s){const group=s.match(/input\[name='([^']+)'\]/);return group?(groups.get(group[1])||[]):[];}};
  const context={window:{},document,sessionStorage:{getItem(){return ''}},URLSearchParams};
  let source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8');
  source=source.replace(/\}\)\(\);\s*$/,'window.test={state,syncMephistoNaming,restoreMephistoNaming,mephistoNamingPayload,captureDestinationForm,restoreDestinationForm,formHasData};})();');
  vm.runInNewContext(source,context);
  const app=context.window.test;app.state.me={profile:{key:'mephisto'}};
  return {app,node,groups,setType(v){type=v}};
}

test('FB and Slots start selected with disabled custom inputs and fallback flags',()=>{
  const {app,node}=harness();app.syncMephistoNaming('create');
  assert.equal(node('#mephisto-source-custom').disabled,true);
  assert.equal(node('#mephisto-approach-custom').disabled,true);
  assert.deepEqual(JSON.parse(JSON.stringify(app.mephistoNamingPayload('create'))),{source:'FB',source_override:false,approach:'Slots',approach_override:false,no_rate:false,multigeo:false});
});

test('custom selection unlocks its field and restores saved explicit choices',()=>{
  const {app,node,groups}=harness();
  app.restoreMephistoNaming('draft',{source:'Custom source',source_override:true,approach:'Crash',approach_override:true});
  assert.equal(node('#draft-mephisto-source-custom').disabled,false);
  assert.equal(node('#draft-mephisto-source-custom').required,true);
  assert.equal(groups.get('draft-mephisto-source-choice').find(r=>r.checked).value,'custom');
  assert.equal(app.mephistoNamingPayload('draft').source,'Custom source');
  assert.equal(app.mephistoNamingPayload('draft').approach,'Crash');
});

test('an incomplete saved custom field remains custom, not a silent FB default',()=>{
  const {app,node,groups}=harness();
  app.restoreMephistoNaming('draft',{source:'',source_override:true,approach:'Slots'});
  assert.equal(groups.get('draft-mephisto-source-choice').find(r=>r.checked).value,'custom');
  assert.equal(node('#draft-mephisto-source-custom').disabled,false);
  assert.equal(app.mephistoNamingPayload('draft').source,'');
});

test('general tasks and Kalisto cannot be blocked by hidden required custom inputs',()=>{
  const {app,node,setType}=harness();
  app.restoreMephistoNaming('create',{source:'Custom',source_override:true});
  setType('general');app.syncMephistoNaming('create');
  assert.equal(node('#mephisto-source-custom').disabled,true);
  assert.equal(node('#mephisto-source-custom').required,false);
  assert.equal(node('#mephisto-naming-fields').classList.contains('hidden'),true);
  setType('destination');app.state.me.profile.key='kalisto';app.syncMephistoNaming('create');
  assert.equal(node('#mephisto-source-custom').disabled,true);
  assert.equal(node('#mephisto-offer-options').classList.contains('hidden'),true);
  assert.equal(node('#mephisto-no-rate').disabled,true);
  assert.equal(node('#mephisto-multigeo').disabled,true);
});

test('offer options are independent, restore into drafts and reset without changing the source text',()=>{
  const {app,node}=harness();
  node('#ticket-body').value='Original offer';
  app.restoreMephistoNaming('create',{no_rate:true,multigeo:false});
  assert.equal(app.mephistoNamingPayload('create').no_rate,true);
  assert.equal(app.mephistoNamingPayload('create').multigeo,false);
  node('#mephisto-multigeo').checked=true;
  const form=app.captureDestinationForm('create');
  assert.equal(form.no_rate,true);assert.equal(form.multigeo,true);
  assert.equal(form.body,'Original offer');
  app.restoreMephistoNaming('draft',app.mephistoNamingPayload('create'));
  assert.equal(node('#draft-mephisto-no-rate').checked,true);
  assert.equal(node('#draft-mephisto-multigeo').checked,true);
  app.restoreMephistoNaming('create');
  assert.equal(node('#mephisto-no-rate').checked,false);
  assert.equal(node('#mephisto-multigeo').checked,false);
  assert.equal(node('#ticket-body').value,'Original offer');
});

test('a form with only an offer option still counts as a draft',()=>{
  const {app}=harness();
  const empty={cap_mode:'lifetime',source_choice:'FB',approach_choice:'Slots',landings:[]};
  assert.equal(Boolean(app.formHasData(empty)),false);
  assert.equal(Boolean(app.formHasData({...empty,no_rate:true})),true);
  assert.equal(Boolean(app.formHasData({...empty,multigeo:true})),true);
});
