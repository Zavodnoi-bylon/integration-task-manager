const test = require("node:test");
const assert = require("node:assert/strict");
const runtime={module:{exports:{}}};
require("node:vm").runInNewContext(require("node:fs").readFileSync(
  require.resolve("../src/dest_miniapp/web/assets/offer-builder.js"),"utf8"),runtime);
const {discover,empty,renderHistory}=runtime.module.exports;

test("version opens on one GEO edit, original and complete results stay collapsed",()=>{
  const rows=Array.from({length:10},(_,i)=>({id:i+1,naming:"Name "+i,link:1,url:"https://example.test/"}));
  const first={number:1,rows,author:"A",time:"2026-12-25T00:00:00Z"};
  const delta={shared:[],rows:[{kind:"changed",id:1,naming:"Product | RU",
    fields:[{field:"geo",before:"HU",after:"RU"}]}]};
  const html=renderHistory([{...first,number:2,closed:true},{...first,number:2,delta},first]);
  const compact=html.split('<details class="ob-full">')[0];
  assert.match(compact,/Завершена версия 2/);
  assert.match(compact,/Изменён 1 дест из 10/);
  assert.match(compact,/Product \| RU/);
  assert.match(compact,/GEO:[\s\S]*HU<\/del> → <ins>RU/);
  assert.doesNotMatch(compact,/Name 1|example.test/);
  assert.equal(html.match(/ob-version" open/g).length,1);
  assert.match(html,/Показать полную версию/);
  assert.match(html,/Исходная версия · 10 дестов/);
});

test("historical labels, names, URLs and comments are text, not markup",()=>{
  const x='<img onerror="attack()">';
  const html=renderHistory([{number:3,author:x,rows:[],time:0,
    delta:{rows:[{kind:"removed",id:1,naming:x,url:x},{kind:"added",id:2,naming:x,url:x}],
      shared:[{field:"parameter",link:1,parameter:x,before:x,after:""},
        {field:"important",before:"",after:x}]}}]);
  assert.doesNotMatch(html,/<img/);
  assert.match(html,/&lt;img/);
  assert.match(html,/Дест №1 · Удалён/);
  assert.match(html,/Дест №2 · Добавлен/);
  assert.match(html,/Важный комментарий/);
});

test("stable numbered URLs retain placeholders and do not reuse deleted numbers",()=>{
  const d=JSON.parse(JSON.stringify(empty()));
  const a="https://example.test/?click={{click}}",b="https://example.test/b",c="https://example.test/c";
  discover(d,[a,b,a].join("\n"));
  assert.deepEqual(d.links.map(l=>[l.id,l.url]),[[1,a],[2,b]]);
  d.ignored.push(d.links.shift().original);
  discover(d,[a,c,b].join("\n"));
  assert.deepEqual(d.links.map(l=>[l.id,l.url]),[[2,b],[3,c]]);
  const restored=JSON.parse(JSON.stringify(d));
  discover(restored,[b,c].join("\n"));
  discover(restored,[a,b,c].join("\n"));
  assert.deepEqual(restored.links.map(l=>l.id),[2,3,4]);
});
