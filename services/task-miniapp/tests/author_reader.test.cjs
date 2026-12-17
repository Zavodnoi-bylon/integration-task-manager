const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');

function render(overrides={}) {
 const nodes=new Map();
 const node=id=>{if(!nodes.has(id))nodes.set(id,{innerHTML:'',addEventListener(){}});return nodes.get(id)};
 const document={addEventListener(){},querySelector:node,querySelectorAll(){return []},
  createElement(){return {textContent:'',get innerHTML(){return this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')}}}};
 const window={};
 let source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8');
 source=source.replace(/\}\)\(\);\s*$/,'window.test={state,renderTicketDetail};})();');
 vm.runInNewContext(source,{window,document,sessionStorage:{getItem(){return ''}},URLSearchParams});
 const app=window.test;app.state.me={profile:{key:'mephisto'},capabilities:{}};
 app.renderTicketDetail({ticket_id:5,ticket_number:7,ticket_type:'general',status:'review',title:'Synthetic',
  description:'Text',created_at:'2026-12-17T10:00:00Z',author_display_name:'Service author',
  is_author:false,can_manage_workflow:false,can_post_message:false,conversation:[],...overrides});
 return node('#ticket-detail').innerHTML;
}
test('author-scoped reader sees author/content with no composer or workflow controls',()=>{
 const html=render();assert.match(html,/Service author/);assert.match(html,/Text/);
 assert.doesNotMatch(html,/id="message-form"|data-action="(?:accept|return|reopen)"/);
});
test('existing buyer-team workflow and composer remain present',()=>{
 const html=render({can_manage_workflow:true,can_post_message:true});
 assert.match(html,/id="message-form"/);assert.match(html,/data-action="accept"/);
});
test('older API responses preserve the existing composer behaviour',()=>{
 assert.match(render({can_post_message:undefined}),/id="message-form"/);
});
