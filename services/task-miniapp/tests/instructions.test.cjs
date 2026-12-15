const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function markup(comment, instructions) {
 const context={window:{},document:{addEventListener(){},createElement(){return {textContent:'',get innerHTML(){return this.textContent.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');}};}},sessionStorage:{getItem(){return ''}},URLSearchParams,setTimeout,clearTimeout};
 let source=fs.readFileSync(path.join(__dirname,'../src/dest_miniapp/web/assets/app.js'),'utf8');
 source=source.replace(/\}\)\(\);\s*$/,'window.test={importantMarkup};})();');
 vm.runInNewContext(source,context);
 return context.window.test.importantMarkup(comment,false,instructions);
}
test('literal advertiser instructions share Important with manual comment and stay escaped',()=>{
 const html=markup('Manual comment',[{source_url_index:1,parameter:'sub1',value:'{{click}}'},
  {source_url_index:2,parameter:'evil',value:'{<img src=x onerror=alert(1)>}'}]);
 assert.match(html,/Manual comment/);assert.match(html,/sub1=\{\{click\}\}/);
 assert.match(html,/Ссылка 1/);assert.match(html,/Ссылка 2/);
 assert.doesNotMatch(html,/<img/);assert.match(html,/&lt;img/);
 assert.equal((html.match(/Важно:/g)||[]).length,1);
});
test('empty instructions preserve old empty/comment behavior',()=>{
 assert.equal(markup('',[]),'');assert.match(markup('Saved comment',[]),/Saved comment/);
});
