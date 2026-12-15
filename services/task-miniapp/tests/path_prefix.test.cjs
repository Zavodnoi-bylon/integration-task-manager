const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const {webcrypto}=require('node:crypto');

function harness(prefix){
 let handler;
 const context={window:{Telegram:{WebApp:{initData:'test-launch'}}},
  document:{documentElement:{dataset:{miniappBasePath:prefix}},addEventListener(){}},
  sessionStorage:{getItem(){return ''},setItem(){},removeItem(){}},crypto:webcrypto,
  TextEncoder,Uint8Array,URLSearchParams,AbortController,setTimeout,clearTimeout,
  fetch:(...args)=>handler(...args)};
 const source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8')
  .replace(/\}\)\(\);\s*$/,'window.check={state,api,authenticate};})();');
 vm.runInNewContext(source,context);
 const app=context.window.check;
 app.state.me={profile:{key:prefix.includes('mephisto')?'mephisto':'kalisto'},session_context:'same'};
 app.state.csrf='old';
 return {app,setFetch(fn){handler=fn;}};
}
const response=(status,body)=>({ok:status<400,status,json:async()=>body});

for(const prefix of ['', '/kalisto', '/mephisto']){
 test((prefix||'root')+': authentication and reads use the configured deployment',async()=>{
  const {app,setFetch}=harness(prefix),calls=[];
  setFetch(async url=>{calls.push(url);return response(200,url.endsWith('/restore')?{csrf_token:'fresh',session_context:'same'}:{items:[]});});
  await app.authenticate();await app.api('/api/tickets?scope=mine&page=2');
  assert.deepEqual(calls,[prefix+'/api/session/restore',prefix+'/api/tickets?scope=mine&page=2']);
 });
 test((prefix||'root')+': CSRF recovery keeps its prefix and mutation identity',async()=>{
  const {app,setFetch}=harness(prefix),calls=[],writes=[];
  setFetch(async(url,options)=>{
   calls.push(url);
   if(url===prefix+'/api/session/restore')return response(200,{csrf_token:'fresh',session_context:'same'});
   writes.push(options.headers);
   return writes.length===1?response(403,{detail:'invalid CSRF token'}):response(201,{ticket_id:7});
  });
  await app.api('/api/tickets/7/messages',{method:'POST',body:{body:'Saved message'}});
  assert.deepEqual(calls,[prefix+'/api/tickets/7/messages',prefix+'/api/session/restore',prefix+'/api/tickets/7/messages']);
  assert.equal(writes[0]['Idempotency-Key'],writes[1]['Idempotency-Key']);
 });
}

for(const endpoint of ['/api/tickets','/api/drafts/7/submit']){
 test('non-JSON server failure preserves the request identity and explains the next step: '+endpoint,async()=>{
  const {app,setFetch}=harness('/mephisto'),keys=[];
  setFetch(async(url,options)=>{keys.push(options.headers['Idempotency-Key']);return {ok:false,status:502,json:async()=>{throw new SyntaxError('HTML upstream error')}};});
  for(let i=0;i<2;i++)await assert.rejects(app.api(endpoint,{method:'POST',body:{type:'destination',body:'Source'}}),error=>{
   assert.equal(error.status,502);
   assert.match(error.message,/Не удалось подтвердить/);
   assert.match(error.message,/перед повторной отправкой/);
   assert.doesNotMatch(error.message,/Тикет не создан/);
   assert.match(error.message,/\u0414\u0430\u043d\u043d\u044b\u0435/);
   assert.match(error.message,/\u0442\u0435\u0445\u043d\u0430\u0440\u044e/);
   return true;
  });
  assert.equal(keys.length,2);assert.equal(keys[0],keys[1]);
 });
}
