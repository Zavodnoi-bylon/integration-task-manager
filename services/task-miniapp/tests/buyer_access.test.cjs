const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function harness(capabilities) {
  const nodes = new Map();
  const node = selector => {
    if (!nodes.has(selector)) {
      const classes = new Set();
      nodes.set(selector, {value:'general',checked:false,disabled:false,textContent:'',innerHTML:'',
        classList:{toggle(name, value) {value ? classes.add(name) : classes.delete(name);},add(name){classes.add(name);},remove(name){classes.delete(name);},contains(name){return classes.has(name);}},
        closest(){return node(selector+'-label');}});
    }
    return nodes.get(selector);
  };
  const radio=node("input[name='ticket-type'][value='destination']");
  const calls=[];
  const context={window:{scrollY:0,scrollTo(){}},sessionStorage:{getItem(){return '';}},document:{addEventListener(){},querySelector:node,
    createElement(){return {textContent:'',get innerHTML(){return this.textContent;}};},
    querySelectorAll(selector){return selector.includes("[value='destination']") ? [radio] : [];}},URLSearchParams};
  let source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8');
  source=source.replace(/\}\)\(\);\s*$/,`toggleCreateType=()=>{};
    loadTickets=()=>calls.push('tickets');loadAdvertisers=()=>calls.push('advertisers');loadDrafts=()=>calls.push('drafts');
    loadHelp=()=>calls.push('help');loadPostbacks=()=>calls.push('postbacks');
    window.test={state,renderIdentity,navigate,actionButtons,goBack};})();`);
  context.calls=calls;
  vm.runInNewContext(source,context);
  const app=context.window.test;
  app.state.me={profile:{key:'mephisto',name:'Mephisto'},links:{},capabilities};
  return {app,node,radio,calls};
}

test('buyer sees only tasks/create and never loads business data',()=>{
  const {app,node,radio,calls}=harness({create_destination:false,offer_drafts:false,tools:false,team_queue:false});
  app.renderIdentity();
  assert.equal(radio.disabled,true);
  assert.equal(radio.closest().classList.contains('hidden'),true);
  assert.equal(node("#bottom-nav button[data-page='tools']").classList.contains('hidden'),true);
  assert.equal(node('#bottom-nav').classList.contains('buyer-mode'),true);
  app.navigate('create');
  assert.deepEqual(calls,[]);
  app.navigate('tools');
  assert.equal(app.state.page,'create');
  app.state.page='detail';app.goBack();
  assert.equal(app.state.page,'tickets');
  assert.deepEqual(calls,['tickets']);
});

test('BDM gets decisions on team ticket without staff controls',()=>{
  const {app}=harness({technical_actions:false});
  let buttons=app.actionButtons({status:'review',ticket_type:'general',is_author:false,can_manage_workflow:true});
  assert.match(buttons,/data-action="accept"/);assert.match(buttons,/data-action="return"/);
  assert.doesNotMatch(buttons,/submit-review|complete/);
  assert.match(app.actionButtons({status:'completed',ticket_type:'general',is_author:false,can_manage_workflow:true}),/reopen/);
  assert.equal(app.actionButtons({status:'review',ticket_type:'general',is_author:false,can_manage_workflow:false}), '');
});
