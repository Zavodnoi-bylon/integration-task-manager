const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const window = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/dest_miniapp/web/assets/form-drafts.js'), 'utf8'), {window});
const {saveWithRecovery, submitWithRecovery} = window.DestinationDrafts;
const form = {body: 'offer', landings: [{label: 'REG', url: 'https://example.test'}], cap: '50'};
const timeout = () => Object.assign(new Error('reply lost'), {status: 408});
const failed = error => async () => {throw error;};
const saved = (status = 'draft') => ({draft_id: 17, version: 4, status,
  form_state: {cap: '50', landings: [{url: 'https://example.test', label: 'REG'}], body: 'offer', no_rate: false},
  ticket_id: status === 'submitted' ? 128 : null, ticket_number: status === 'submitted' ? 9 : null});

test('a committed autosave with a lost reply is confirmed without a second write', async () => {
  let calls = 0;
  const result = await saveWithRecovery(async () => {calls++; throw timeout();}, async () => saved(), {form_state: form});
  assert.equal(result.draft_id, 17); assert.equal(result.version, 4); assert.equal(calls, 1);
});
test('submitted matching form keeps its stable draft identity for idempotent replay', async () => {
  const result = await saveWithRecovery(failed(Object.assign(new Error('hidden submitted draft'), {status: 404})), async () => saved('submitted'), {form_state: form});
  assert.equal(result.draft_id, 17); assert.equal(result.status, 'submitted');
});
test('a lost submit response resolves only a confirmed submitted matching form', async () => {
  let writes = 0;
  const result = await submitWithRecovery(async () => {writes++; throw timeout();}, async () => saved('submitted'), form);
  assert.equal(result.ticket_id, 128); assert.equal(result.ticket_number, 9); assert.equal(result.replayed, true);
  assert.equal(writes, 1);
});
test('unknown or still pending submission never reports success or retries creation', async () => {
  const error = timeout();
  await assert.rejects(submitWithRecovery(failed(error), async () => saved(), form), actual => actual === error);
  await assert.rejects(submitWithRecovery(failed(error), async () => {throw new Error('offline');}, form), actual => actual === error);
});
test('other-device changes or changed landing order must not acknowledge our save', async () => {
  const error = timeout();
  for (const changed of [{...saved(), form_state: {...form, cap: '100'}}, {...saved(), form_state: {...form, landings: []}}]) {
    await assert.rejects(saveWithRecovery(failed(error), async () => changed, {form_state: form}), actual => actual === error);
  }
});
test('cancelled, missing or malformed recovery cannot clear an uncertain request', async () => {
  const error = timeout();
  for (const current of [null, {...saved(), status: 'cancelled'}, {...saved(), version: null}]) {
    await assert.rejects(saveWithRecovery(failed(error), async () => current, {form_state: form}), actual => actual === error);
  }
});
test('validation and CAS conflicts keep their original errors and never run recovery', async () => {
  let reads = 0;
  for (const status of [400, 403, 409, 422, 429]) {
    const error = Object.assign(new Error('explicit refusal'), {status});
    await assert.rejects(saveWithRecovery(failed(error), async () => {reads++; return saved();}, {form_state: form}), actual => actual === error);
  }
  assert.equal(reads, 0);
});
test('successful responses do not trigger any additional lookup', async () => {
  let reads = 0;
  const expected = {ticket_id: 128};
  const result = await submitWithRecovery(async () => expected, async () => {reads++;}, form);
  assert.equal(result, expected); assert.equal(reads, 0);
});
