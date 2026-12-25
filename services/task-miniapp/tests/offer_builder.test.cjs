const test = require("node:test");
const assert = require("node:assert/strict");
const runtime={module:{exports:{}}};
require("node:vm").runInNewContext(require("node:fs").readFileSync(
  require.resolve("../src/dest_miniapp/web/assets/offer-builder.js"),"utf8"),runtime);
const {discover,empty}=runtime.module.exports;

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
