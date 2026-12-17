const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const window={};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/form-drafts.js'),'utf8'),{window,structuredClone,setTimeout,clearTimeout});
const {FormAutosave,reconcileFormEntry,sameDraftForm}=window.DestinationDrafts;
const original={body:'Original offer',cap:'20',no_rate:false,multigeo:false,landings:[]};
const conflict=()=>Object.assign(new Error('CAS conflict'),{code:'draft_conflict',status:409});
const current=(form=original,version=19)=>({draft_id:273,form_id:'stable-form',status:'draft',version,form_state:structuredClone(form)});
function harness({latest=original,saved=original,version=18,blocked=false,inflight=null,read,write}={}){
 const rows=new Map();const entry={key:'actor:profile:form',form_id:'stable-form',draft_id:273,
  version,latest:structuredClone(latest),saved:structuredClone(saved),inflight:structuredClone(inflight),blocked};
 const save=new FormAutosave({entry,read,write,store:async row=>rows.set(row.key,structuredClone(row)),remove:async key=>rows.delete(key)});
 return {save,rows,entry};
}
test('own failed submit advances server version and the next autosave safely rebases once',async()=>{
 const latest={...original,body:'Local correction'};const calls=[];let reads=0;
 const {save}=harness({latest,read:async()=>{reads++;return current()},write:async(_,payload)=>{
  calls.push(structuredClone(payload));if(calls.length===1)throw conflict();return {draft_id:273,version:20};
 }});
 await save.flush();
 assert.deepEqual(calls.map(row=>row.expected_version),[18,19]);assert.equal(reads,1);
 assert.equal(save.entry.version,20);assert.equal(save.entry.blocked,false);assert.equal(save.entry.saved.body,'Local correction');
});
test('confirmed source/option choices preserved by a failed submit are a known baseline',async()=>{
 const selected={...original,no_rate:true,multigeo:true,rate_omission_confirmed:true,multigeo_confirmed:true};
 const latest={...selected,body:'Correction after processing error'};let calls=0;
 const {save}=harness({latest,read:async()=>current(selected),write:async()=>{if(++calls===1)throw conflict();return {draft_id:273,version:20}}});
 await save.rememberSubmission(selected);await save.flush();
 assert.equal(calls,2);assert.equal(save.entry.saved.no_rate,true);assert.equal(save.entry.saved.multigeo_confirmed,true);
});
test('a genuine other-device edit stays blocked and keeps all local text',async()=>{
 const local={...original,body:'Local changes'};const remote={...original,body:'Other device changes'};let writes=0,reads=0;
 const {save,rows}=harness({latest:local,read:async()=>{reads++;return current(remote)},write:async()=>{writes++;throw conflict()}});
 await assert.rejects(save.flush(),/CAS/);assert.equal(writes,1);assert.equal(reads,1);
 assert.equal(save.entry.blocked,true);assert.equal(rows.get(save.entry.key).latest.body,'Local changes');assert.equal(save.entry.version,18);
 await assert.rejects(save.flush());assert.equal(writes,1,'reload must not write over real remote edits');
});
test('restoring a blocked but unchanged local copy does not invent another-device conflict',async()=>{
 let writes=0;const {save,rows}=harness({blocked:true,read:async()=>current(original,18),write:async()=>{writes++;throw Error('unnecessary write')}});
 await save.detach();assert.equal(save.entry.blocked,false);assert.equal(save.stopped,true);assert.equal(writes,0);assert.equal(rows.size,0);
});
test('persisted blocked copy recognises its own server save and preserves newer local typing',async()=>{
 const local={...original,cap:'30'};const calls=[];
 const {save}=harness({blocked:true,latest:local,read:async()=>current(),write:async(_,payload)=>{calls.push(payload.expected_version);return {draft_id:273,version:20}}});
 await save.detach();assert.deepEqual(calls,[19]);assert.equal(save.entry.saved.cap,'30');
});
test('a committed inflight save is acknowledged before a newer local edit is sent',async()=>{
 const middle={...original,cap:'30'},latest={...original,cap:'40'};const calls=[];
 const {save}=harness({latest,inflight:{expected_version:18,form_state:middle},read:async()=>current(middle),write:async(_,payload)=>{
  calls.push(structuredClone(payload));if(calls.length===1)throw conflict();return {draft_id:273,version:20};
 }});
 await save.flush();assert.deepEqual(calls.map(row=>[row.expected_version,row.form_state.cap]),[[18,'30'],[19,'40']]);
});
test('a race after reconciliation stops after one read/retry and retains the local copy',async()=>{
 let writes=0,reads=0;const {save,rows}=harness({latest:{...original,cap:'30'},read:async()=>{reads++;return current()},write:async()=>{writes++;throw conflict()}});
 await assert.rejects(save.flush());assert.equal(writes,2);assert.equal(reads,1);assert.equal(save.entry.blocked,true);assert.equal(rows.size,1);
});
test('unavailable lookup never turns a conflict into an unverified write',async()=>{
 let writes=0;const {save}=harness({latest:{...original,cap:'30'},read:async()=>{throw Error('offline')},write:async()=>{writes++;throw conflict()}});
 await assert.rejects(save.flush());assert.equal(writes,1);assert.equal(save.entry.blocked,true);
});
test('reconciliation rejects unavailable/submitted/foreign/older/malformed states without mutation',()=>{
 const {entry}=harness();const before=structuredClone(entry);
 for(const remote of [null,{...current(),status:'submitted'},{...current(),status:'cancelled'},
  {...current(),draft_id:274},{...current(),form_id:'other-form'},current(original,17),current(original,'19'),{...current(),form_state:null}]){
  assert.equal(reconcileFormEntry(entry,remote),false);assert.deepEqual(entry,before);
 }
});
test('normalisation accepts empty server defaults but rejects actual fields and landing reordering',()=>{
 assert.equal(sameDraftForm(original,{...original,cap_mode:'lifetime',source_choice:'FB',approach_choice:'Slots',rate_omission_confirmed:false}),true);
 assert.equal(sameDraftForm(original,{...original,rate_omission_confirmed:true}),false);
 assert.equal(sameDraftForm(original,{...original,no_rate:true}),false);
 const a={landings:[{label:'REG',url:'https://a.test'},{label:'Wheel',url:'https://b.test'}]};
 assert.equal(sameDraftForm(a,{landings:[...a.landings].reverse()}),false);
});
