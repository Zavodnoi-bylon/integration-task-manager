const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=name=>fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets',name),'utf8');
function harness(server){
 const nodes=new Map(),calls=[],notices=[];let values={body:'Local correction',cap:'20',landings:[]};
 const node=s=>{
  if(!nodes.has(s)){const hidden=new Set(['hidden']);nodes.set(s,{value:'',open:false,disabled:false,options:[],
   classList:{add:x=>hidden.add(x),remove:x=>hidden.delete(x),toggle(x,on){on?hidden.add(x):hidden.delete(x)},contains:x=>hidden.has(x)},
   showModal(){this.open=true},close(){this.open=false},textContent:'',addEventListener(){},querySelectorAll(){return []}});}
  return nodes.get(s);
 };
 const window={};const document={addEventListener(){},querySelector:node,querySelectorAll(){return []}};
 const context={window,document,structuredClone,setTimeout,clearTimeout,sessionStorage:{getItem(){return ''}},URLSearchParams,crypto:{randomUUID:()=> 'unused'}};
 vm.runInNewContext(read('form-drafts.js'),context);
 window.DestinationDrafts.store=async()=>{};window.DestinationDrafts.remove=async()=>{};
 const setup=`needsCreateSave=()=>false;loadDraftAdvertisers=async()=>{};setCapMode=()=>{};syncCapInput=()=>{};renderLandingRows=()=>{};syncAutoNaming=()=>{};restoreMephistoNaming=()=>{};toggleDraftType=()=>{};buildKalistoNaming=()=>'';showSubmitError=()=>{};
 restoreDestinationForm=(context,form)=>{document.querySelector('#draft-body').value=form.body};captureDestinationForm=()=>window.formValues;toast=text=>window.notices.push(text);
 window.check={state,openDraft,getConflict:()=>draftConflict,getSave:()=>formSaves.draft,setApi:fn=>api=fn};`;
 vm.runInNewContext(read('app.js').replace(/\}\)\(\);\s*$/,setup+'})();'),context);
 window.formValues=values;window.notices=notices;
 const app=window.check;app.state.me={profile:{key:'mephisto'},session_context:'actor',capabilities:{create_destination:true}};
 app.setApi(async(path,options)=>{calls.push({path,options});if(options?.method)throw Error('must not write on open');if(server instanceof Error)throw server;return structuredClone(server)});
 return {app,node,calls,notices,values};
}
const original={body:'Original offer',cap:'20',landings:[]};
const server=(form=original,version=19)=>({draft_id:273,form_id:'same-form',status:'draft',version,
 ticket_type:'destination',edited_body:form.body,form_state:form,client_comment:'',details:{}});
const local=()=>({key:'actor:273',scope:'mephisto:actor',form_id:'same-form',draft_id:273,version:18,blocked:true,
 saved:structuredClone(original),latest:{...original,body:'Local correction'},inflight:null});

test('opening our unchanged local copy does not show a false conflict or write remotely',async()=>{
 const {app,node,calls,notices}=harness(server(original,18));await app.openDraft(273,local());
 assert.equal(node('#draft-dialog').open,true);assert.equal(node('#draft-body').value,'Local correction');
 assert.equal(app.getConflict(),false);assert.equal(app.getSave().entry.blocked,false);assert.equal(calls.length,1);assert.deepEqual(notices,[]);
});
test('opening a local copy recognises a confirmed server preservation after our failed submit',async()=>{
 const {app,node,calls}=harness(server());await app.openDraft(273,local());
 assert.equal(app.getConflict(),false);assert.equal(app.state.currentDraft.version,19);assert.equal(app.getSave().entry.version,19);
 assert.equal(node('#draft-body').value,'Local correction');assert.equal(calls.length,1);
});
test('a genuinely changed remote form still blocks the local copy without losing typed text',async()=>{
 const {app,node,calls}=harness(server({...original,body:'Another device'}));await app.openDraft(273,local());
 assert.equal(app.getConflict(),true);assert.equal(app.getSave().entry.blocked,true);assert.equal(node('#draft-body').value,'Local correction');assert.equal(calls.length,1);
});
test('an unavailable server cannot be treated as a confirmed unchanged version',async()=>{
 const {app,node,calls}=harness(new Error('offline'));await app.openDraft(273,local());
 assert.equal(app.getConflict(),true);assert.equal(node('#draft-body').value,'Local correction');assert.equal(calls.length,1);
});
