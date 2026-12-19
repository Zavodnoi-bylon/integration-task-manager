const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
function harness(){
 const nodes=new Map(),calls=[];let focused='';
 const node=s=>{if(!nodes.has(s)){const classes=new Set(['hidden']);nodes.set(s,{value:'',textContent:'',open:false,disabled:false,
  classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),contains:x=>classes.has(x),toggle(x,on){on?classes.add(x):classes.delete(x)}},
  focus(){focused=s},close(){this.open=false},querySelectorAll(){return []}});}return nodes.get(s)};
 const window={confirm(){throw Error('Native confirmation must never open')},scrollTo(){}};
 const context={window,document:{addEventListener(){},querySelector:node,querySelectorAll(){return []}},sessionStorage:{getItem(){return ''}},URLSearchParams,setTimeout(){return 0},clearTimeout(){}};
 const source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8').replace(/\}\)\(\);\s*$/,`needsCreateSave=()=>false;loadDrafts=async()=>{};recoverFormDrafts=async()=>{};toast=()=>{};
 window.check={state,requestDraftDeletion,cancelDraftDeletion,deleteCurrentDraft,saveCurrentDraft,submitCurrentDraft,goBack,
  getTarget:()=>draftDeleteTarget,getPending:()=>draftMutationPending,setSave:save=>formSaves.draft=save,setApi:fn=>api=fn};})();`);
 vm.runInNewContext(source,context);const app=window.check;
 app.state.me={profile:{key:'mephisto'},capabilities:{create_destination:true}};
 app.state.currentDraft={draft_id:1,version:7};node('#draft-dialog').open=true;
 app.setApi(async(url,options)=>{calls.push({url,options});return null});
 return{app,node,calls,focused:()=>focused};
}
test('request focuses inline Cancel and sends no deletion; cancellation retains the draft',()=>{
 const {app,node,calls,focused}=harness();app.requestDraftDeletion();
 assert.equal(node('#draft-delete-confirmation').classList.contains('hidden'),false);
 assert.equal(focused(),'#draft-delete-cancel');assert.equal(calls.length,0);
 assert.equal(node('#draft-submit').disabled,true);assert.equal(node('#draft-delete-confirm').disabled,false);
 app.cancelDraftDeletion();assert.equal(app.getTarget(),null);assert.equal(app.state.currentDraft.draft_id,1);
 assert.equal(node('#draft-dialog').open,true);assert.equal(node('#draft-save').disabled,false);assert.equal(calls.length,0);
});
test('Back first cancels the inline question without closing the draft or deleting it',()=>{
 const {app,node,calls}=harness();app.requestDraftDeletion();app.goBack();
 assert.equal(app.getTarget(),null);assert.equal(node('#draft-dialog').open,true);assert.equal(calls.length,0);
});
test('confirmed delete waits for autosave, uses its latest version and rejects duplicate clicks',async()=>{
 const {app,node,calls}=harness();let release;const waiting=new Promise(r=>release=r);let discarded=0;
 app.setSave({async flush(){await waiting;app.state.currentDraft.version=8},async discard(){discarded++}});
 app.requestDraftDeletion();const pending=app.deleteCurrentDraft();
 assert.equal(app.getPending(),true);assert.equal(node('#draft-delete-confirm').disabled,true);
 app.cancelDraftDeletion();assert.equal(app.getTarget(),1);
 await app.deleteCurrentDraft();await app.submitCurrentDraft();await app.saveCurrentDraft();assert.equal(calls.length,0);
 release();await pending;
 assert.equal(calls.length,1);assert.equal(calls[0].url,'/api/drafts/1');assert.equal(calls[0].options.method,'DELETE');
 assert.equal(calls[0].options.body.expected_version,8);assert.equal(discarded,1);assert.equal(app.state.currentDraft,null);
 assert.equal(node('#draft-dialog').open,false);assert.equal(app.getTarget(),null);assert.equal(app.getPending(),false);
});
test('failed flush preserves the draft and restores usable controls without DELETE',async()=>{
 const {app,node,calls}=harness();app.setSave({async flush(){throw Error('offline')}});app.requestDraftDeletion();await app.deleteCurrentDraft();
 assert.equal(calls.length,0);assert.equal(app.state.currentDraft.draft_id,1);assert.equal(node('#draft-dialog').open,true);
 assert.equal(app.getTarget(),null);assert.equal(app.getPending(),false);assert.equal(node('#draft-delete').disabled,false);
});
test('server version conflict keeps the draft and existing conflict protection',async()=>{
 const {app,node}=harness();app.setApi(async()=>{throw Object.assign(Error('conflict'),{code:'draft_conflict'})});
 app.requestDraftDeletion();await app.deleteCurrentDraft();
 assert.equal(app.state.currentDraft.draft_id,1);assert.equal(node('#draft-dialog').open,true);
 assert.equal(node('#draft-conflict').classList.contains('hidden'),false);assert.equal(node('#draft-submit').disabled,true);
 assert.equal(app.getPending(),false);assert.equal(app.getTarget(),null);
});
test('confirmation cannot delete another draft and delete without a request is rejected',async()=>{
 const {app,calls}=harness();await app.deleteCurrentDraft();assert.equal(calls.length,0);
 app.requestDraftDeletion();app.state.currentDraft={draft_id:2,version:4};await app.deleteCurrentDraft();
 assert.equal(calls.length,0);assert.equal(app.state.currentDraft.draft_id,2);
});
