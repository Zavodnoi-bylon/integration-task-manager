const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
function render(changes={}) {
  const nodes=new Map();
  const node=s=>{if(!nodes.has(s))nodes.set(s,{innerHTML:'',addEventListener(){}});return nodes.get(s)};
  const window={};
  const ctx={window,document:{addEventListener(){},querySelector:node,querySelectorAll(){return []},createElement(){return {textContent:'',get innerHTML(){return this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')}}}},sessionStorage:{getItem(){return ''}},URLSearchParams};
  const source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8').replace(/\}\)\(\);\s*$/,'window.check={state,renderTicketDetail,deserializeLandingRows,serializeLandingRows};})();');
  vm.runInNewContext(source,ctx);
  window.check.state.me={capabilities:{}};
  window.check.renderTicketDetail({ticket_id:293,ticket_number:85,ticket_type:'destination',status:'completed',description:'Manual processing',created_at:'2026-11-30T14:14:23Z',author_display_name:'Author',important_comment:'Extra landings <script>',destination_results:[],...changes});
  return {html:node('#ticket-detail').innerHTML,app:window.check};
}
test('important comment remains visible when formatting failed and no results exist',()=>{
  const {html}=render();assert.match(html,/Важно:/);assert.match(html,/Extra landings &lt;script&gt;/);assert.equal((html.match(/important-comment/g)||[]).length,1);
});
test('all three labeled namings and links are visible with only one important block',()=>{
  const {html}=render({destination_results:['REG','Wheel','Wheel2'].map((label,i)=>({naming:`Base | ${label}`,url:`https://example.test/?landing=${i}`}))});
  for(const label of ['REG','Wheel','Wheel2'])assert.ok(html.includes(`Base | ${label}`));
  assert.equal((html.match(/class="destination-url"/g)||[]).length,3);assert.equal((html.match(/important-comment/g)||[]).length,1);
});
test('empty comment stays hidden, and new advertiser notice survives fallback',()=>{
  assert.doesNotMatch(render({important_comment:''}).html,/important-comment/);
  assert.match(render({important_comment:'',new_advertiser:true}).html,/Новый рекл/);
});
test('unfinished draft rows retain label and URL separately after a roundtrip',()=>{
  const {app}=render();const rows=[{label:'REG:',url:'https://example.test/?a=1&b=%2F'},{label:'Another label',url:''},{label:'',url:'broken URL'}];
  const restored=app.deserializeLandingRows(app.serializeLandingRows(rows));assert.equal(JSON.stringify(restored),JSON.stringify(rows));
});
test('old single URL and labeled free text drafts open as editable rows',()=>{
  const {app}=render();assert.equal(app.deserializeLandingRows('https://example.test/')[0].label,'');
  const rows=app.deserializeLandingRows('REG https://example.test/?a=1\nWheel - https://example.test/?a=2');
  assert.equal(rows[0].label,'REG');assert.equal(rows[1].label,'Wheel');assert.equal(rows[1].url,'https://example.test/?a=2');
});
