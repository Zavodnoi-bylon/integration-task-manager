const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
function harness(write, entry = null) {
  const window = {}, rows = new Map();
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/dest_miniapp/web/assets/form-drafts.js'), 'utf8'),
    {window, structuredClone, setTimeout, clearTimeout});
  const save = new window.DestinationDrafts.FormAutosave({
    entry: entry || {key: 'actor:profile:form', version: 0, latest: null, saved: null, inflight: null}, write,
    store: async row => rows.set(row.key, structuredClone(row)), remove: async key => rows.delete(key),
  });
  return {save, rows};
}
test('flush serialises overlapping writes and persists the latest keystroke before leaving', async () => {
  const calls = []; let resolve;
  const {save, rows} = harness(async (_, payload) => {
    calls.push(structuredClone(payload));
    if (calls.length === 1) await new Promise(r => resolve = r);
    return {draft_id: 7, version: calls.length};
  });
  save.update({cap: '5'}); const pending = save.flush();
  while (!resolve) await new Promise(r => setImmediate(r));
  save.update({cap: '50'}); const leave = save.detach();
  resolve(); await Promise.all([pending, leave]);
  assert.equal(calls.length, 2); assert.equal(calls[1].expected_version, 1);
  assert.equal(calls[1].form_state.cap, '50'); assert.equal(rows.size, 0);
});
test('network failure retains both the form and durable retry payload', async () => {
  const {save, rows} = harness(async () => {throw new Error('offline');});
  save.update({source_choice: 'custom', source_custom: ''});
  await assert.rejects(save.detach(), /offline/);
  assert.equal(save.stopped, false);
  assert.equal(rows.get(save.entry.key).inflight.form_state.source_choice, 'custom');
});
test('a lost response is replayed before newer local edits after a reload', async () => {
  const first = harness(async () => {throw new Error('response lost');});
  first.save.update({body: 'A'}); await assert.rejects(first.save.flush());
  first.save.update({body: 'B'}); clearTimeout(first.save.timer); await first.save.storage;
  const calls = [], second = harness(async (_, payload) => {
    calls.push(structuredClone(payload)); return {draft_id: 7, version: calls.length};
  }, structuredClone(first.rows.get(first.save.entry.key)));
  await second.save.detach();
  assert.deepEqual(calls.map(c => c.form_state.body), ['A', 'B']);
  assert.equal(calls[1].expected_version, 1);
});
test('conflicts never clear the local copy or advance its version', async () => {
  const {save, rows} = harness(async () => {throw Object.assign(new Error('changed'), {code: 'draft_conflict'});});
  save.update({body: 'my changes'}); await assert.rejects(save.detach());
  assert.equal(save.entry.version, 0); assert.equal(rows.size, 1); assert.equal(save.stopped, false);
  assert.equal(save.entry.blocked, true);
  let writes = 0;
  const recovered = harness(async () => {writes++;}, structuredClone(rows.get(save.entry.key)));
  await assert.rejects(recovered.save.detach());
  assert.equal(writes, 0, 'known conflicts must never be retried automatically after reload');
});
test('unchanged autosave has no additional request and keeps one stable draft identity', async () => {
  let calls = 0;
  const {save} = harness(async () => ({draft_id: 7, version: ++calls}));
  save.update({body: 'same'}); await save.flush();
  save.update({body: 'same'}); await save.detach();
  assert.equal(calls, 1); assert.equal(save.entry.draft_id, 7);
});
test('a local storage error cannot prevent an online save or confirmed detach', async () => {
  const {save} = harness(async () => ({draft_id: 7, version: 1}));
  save.store = async () => {throw new Error('quota');};
  save.remove = async () => {throw new Error('quota');};
  save.update({body: 'online'}); await save.detach();
  assert.equal(save.stopped, true); assert.equal(save.entry.draft_id, 7);
});
