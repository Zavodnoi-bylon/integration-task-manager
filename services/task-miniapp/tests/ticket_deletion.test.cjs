const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
function harness(){
 const nodes=new Map(),calls=[];
 const node=s=>{if(!nodes.has(s))nodes.set(s,{innerHTML:'',textContent:'',disabled:false,open:false,returnValue:'',listeners:[],classList:{add(){},remove(){},toggle(){}},querySelector(){return null},addEventListener(type,fn){if(type==='close')this.listeners.push(fn)},showModal(){this.open=true},close(value){this.open=false;this.returnValue=value;const listeners=this.listeners.splice(0);listeners.forEach(fn=>fn())}});return nodes.get(s)};
 const window={scrollTo(){}};
 const ctx={window,document:{addEventListener(){},querySelector:node,querySelectorAll(){return []},createElement(){return {textContent:'',get innerHTML(){return this.textContent}}}},sessionStorage:{getItem(){return ''}},URLSearchParams,setTimeout(){return 0},clearTimeout(){}};
 let source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8').replace(/\}\)\(\);\s*$/,'window.check={state,deleteTicketButton,deleteCurrentTicket,goBack,setApi:fn=>api=fn};})();');
 vm.runInNewContext(source,ctx);const app=window.check;
 app.state.me={profile:{key:'mephisto'},capabilities:{delete_tickets:true,create_destination:false,offer_drafts:false}};
 app.state.page='detail';app.state.currentTicket={ticket_id:101,ticket_number:12};
 app.setApi(async(url,options)=>{calls.push({url,options});return url.startsWith('/api/tickets?')?{items:[],total:0,page:1,page_size:50,has_next:false}:{};});
 return {app,node,calls};
}
test('delete button is absent without the server capability',()=>{
 const {app}=harness();app.state.me.capabilities.delete_tickets=false;assert.equal(app.deleteTicketButton(),'');
 app.state.me.capabilities.delete_tickets=true;assert.match(app.deleteTicketButton(),/Удалить тикет/);
});
test('Back cancels confirmation and sends no deletion',async()=>{
 const {app,node,calls}=harness();const pending=app.deleteCurrentTicket();
 assert.equal(node('#ticket-delete-title').textContent,'Удалить тикет #12?');app.goBack();await pending;
 assert.equal(calls.length,0);assert.equal(app.state.page,'detail');
});
test('confirmation deletes the internal ID with the public number and returns to the list',async()=>{
 const {app,node,calls}=harness();const pending=app.deleteCurrentTicket();node('#ticket-delete-dialog').close('confirm');await pending;
 assert.equal(calls[0].url,'/api/tickets/101');assert.equal(calls[0].options.method,'DELETE');
 assert.equal(calls[0].options.body.ticket_number,12);assert.equal(app.state.page,'tickets');
});
test('failure preserves the card and re-enables its delete button',async()=>{
 const {app,node}=harness();app.setApi(async()=>{throw new Error('Delivery in progress')});
 const pending=app.deleteCurrentTicket();node('#ticket-delete-dialog').close('confirm');await pending;
 assert.equal(app.state.page,'detail');assert.equal(app.state.currentTicket.ticket_id,101);assert.equal(node('#ticket-delete-button').disabled,false);
});
test('a confirmed dialog cannot delete after navigating to another card',async()=>{
 const {app,node,calls}=harness();const pending=app.deleteCurrentTicket();app.state.currentTicket={ticket_id:102,ticket_number:13};node('#ticket-delete-dialog').close('confirm');await pending;assert.equal(calls.length,0);
});
