const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const {webcrypto}=require('node:crypto');
function harness(){
 const storage=new Map();let handler;
 const context={window:{Telegram:{WebApp:{initData:'stale-launch-data'}}},document:{addEventListener(){}},sessionStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},crypto:webcrypto,TextEncoder,Uint8Array,URLSearchParams,AbortController,setTimeout,clearTimeout,fetch:(...args)=>handler(...args)};
 let source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8').replace(/\}\)\(\);\s*$/,'window.check={state,api,authenticate};})();');
 vm.runInNewContext(source,context);context.window.check.state.me={profile:{key:'mephisto'},session_context:'same'};
 context.window.check.state.csrf='old';return {app:context.window.check,setFetch:fn=>handler=fn};
}
const response=(status,body)=>({ok:status<400,status,json:async()=>body});
const restored=()=>response(200,{csrf_token:'fresh',session_context:'same'});
test('cold WebView restores its cookie without reusing old Telegram initData',async()=>{
 const {app,setFetch}=harness(),calls=[];
 setFetch(async(url)=>{calls.push(url);assert.equal(url,'/api/session/restore');return restored()});
 await app.authenticate();assert.deepEqual(calls,['/api/session/restore']);assert.equal(app.state.csrf,'fresh');
});
test('CSRF recovery retries once with the original idempotency key',async()=>{
 const {app,setFetch}=harness(),writes=[];
 setFetch(async(url,options)=>{if(url==='/api/session/restore')return restored();writes.push(options.headers);return writes.length===1?response(403,{detail:'invalid CSRF token'}):response(201,{ticket_id:7})});
 await app.api('/api/tickets/7/messages',{method:'POST',body:{body:'Unsent text',visibility:'public'}});
 assert.equal(writes.length,2);assert.equal(writes[0]['Idempotency-Key'],writes[1]['Idempotency-Key']);assert.equal(writes[1]['X-CSRF-Token'],'fresh');
});
test('ordinary 403 never starts another login',async()=>{
 const {app,setFetch}=harness();let calls=0;
 setFetch(async()=>{calls++;return response(403,{detail:'operation forbidden'})});
 await assert.rejects(app.api('/api/tickets/7'),e=>e.status===403);assert.equal(calls,1);
});
test('account switch prevents automatic replay of a mutation',async()=>{
 const {app,setFetch}=harness();let writes=0;
 setFetch(async(url)=>url==='/api/session/restore'?response(200,{csrf_token:'other',session_context:'other-user'}):(writes++,response(401,{detail:'session expired'})));
 await assert.rejects(app.api('/api/tickets/7/messages',{method:'POST',body:{body:'Private'}}),e=>e.status===403);
 assert.equal(writes,1);assert.equal(app.state.csrf,'old');
});
test('expired cookie and stale launch data stop without retrying the mutation',async()=>{
 const {app,setFetch}=harness(),calls=[];
 setFetch(async(url)=>{calls.push(url);return response(401,{detail:url==='/api/session'?'invalid initData':'session expired'})});
 await assert.rejects(app.api('/api/tickets/7/messages',{method:'POST',body:{body:'Preserve'}}),e=>e.status===401);
 assert.deepEqual(calls,['/api/tickets/7/messages','/api/session/restore','/api/session']);
});

test('a new WebView authenticates its signed Telegram launch before accepting an old account cookie',async()=>{
 const {app,setFetch}=harness(),calls=[];
 app.state.me=null;
 setFetch(async(url,options)=>{
  calls.push(url);
  if(url==='/api/session'){
   assert.equal(JSON.parse(options.body).init_data,'stale-launch-data');
   return response(201,{csrf_token:'current-account',session_context:'current-account'});
  }
  return response(200,{csrf_token:'other-account',session_context:'other-account'});
 });
 await app.authenticate();
 assert.deepEqual(calls,['/api/session']);
 assert.equal(app.state.sessionContext,'current-account');
});

test('reload with old launch data can restore the same cookie but forwards its signed identity',async()=>{
 const {app,setFetch}=harness(),calls=[];
 app.state.me=null;
 setFetch(async(url,options)=>{
  calls.push(url);
  assert.equal(JSON.parse(options.body).init_data,'stale-launch-data');
  return url==='/api/session'?response(401,{detail:'invalid initData'}):restored();
 });
 await app.authenticate();
 assert.deepEqual(calls,['/api/session','/api/session/restore']);
 assert.equal(app.state.sessionContext,'same');
});

test('stale launch for another account cannot fall back to its cached cookie',async()=>{
 const {app,setFetch}=harness(),calls=[];
 app.state.me=null;
 setFetch(async(url)=>{calls.push(url);return response(401,{detail:'session identity mismatch'});});
 await assert.rejects(app.authenticate(),error=>error.status===401&&/другому Telegram-аккаунту/.test(error.message));
 assert.deepEqual(calls,['/api/session','/api/session/restore']);
 assert.equal(app.state.sessionContext,undefined);
});
