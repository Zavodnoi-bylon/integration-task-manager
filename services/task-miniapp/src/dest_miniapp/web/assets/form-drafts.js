/* Durable autosave queue. No credentials are stored; records are partitioned
 * by the authenticated account/profile. PostgreSQL remains authoritative. */
(() => {
  "use strict";
  function sameForm(expected, actual) {
    if (expected === null || typeof expected !== "object") return expected === actual;
    if (Array.isArray(expected)) return Array.isArray(actual) && expected.length === actual.length && expected.every((value, i) => sameForm(value, actual[i]));
    return actual !== null && typeof actual === "object" && !Array.isArray(actual)
      && Object.keys(expected).every(key => sameForm(expected[key], actual[key]));
  }
  function sameDraftForm(expected, actual) {
    if (!expected || !actual || typeof expected !== "object" || typeof actual !== "object") return expected === actual;
    const defaults = {cap_mode: "lifetime", source_choice: "FB", approach_choice: "Slots"};
    const empty = (key, value) => Object.hasOwn(defaults, key) ? defaults[key]
      : typeof value === "string" ? "" : typeof value === "boolean" ? false
      : Array.isArray(value) ? [] : value === null ? null : undefined;
    for (const key of new Set([...Object.keys(expected), ...Object.keys(actual)])) {
      const left = Object.hasOwn(expected, key) ? expected[key] : empty(key, actual[key]);
      const right = Object.hasOwn(actual, key) ? actual[key] : empty(key, expected[key]);
      if (!sameForm(left, right) || !sameForm(right, left)) return false;
    }
    return true;
  }
  function reconcileFormEntry(entry, current) {
    if (!current || current.status !== "draft" || !current.form_state ||
        !Number.isInteger(current.draft_id) || current.draft_id <= 0 ||
        !Number.isInteger(current.version) || current.version < 1 || current.version < entry.version ||
        (entry.draft_id && entry.draft_id !== current.draft_id) ||
        (entry.form_id && current.form_id && entry.form_id !== current.form_id)) return false;
    if (current.version > entry.version && ![entry.saved, entry.inflight?.form_state, entry.submission]
      .some(form => form && sameDraftForm(form, current.form_state))) return false;
    entry.draft_id = current.draft_id;
    entry.version = current.version;
    entry.saved = structuredClone(current.form_state);
    if (entry.inflight) {
      if (sameDraftForm(entry.inflight.form_state, current.form_state)) entry.inflight = null;
      else entry.inflight.expected_version = current.version;
    }
    entry.blocked = false;
    return true;
  }
  function uncertain(error) {
    return !Number.isInteger(error.status) || error.status === 408 || error.status === 404 || error.status >= 500;
  }
  async function confirmedAfterFailure(write, read, form, submittedOnly) {
    try { return await write(); }
    catch (error) {
      if (!uncertain(error)) throw error;
      let current;
      try { current = await read(); } catch (_) { throw error; }
      if (!current || !sameForm(form, current.form_state)) throw error;
      if (submittedOnly) {
        if (current.status !== "submitted" || !Number.isInteger(current.ticket_id) || current.ticket_id <= 0) throw error;
        return {ticket_id: current.ticket_id, ticket_number: current.ticket_number, replayed: true};
      }
      if (!["draft", "submitted"].includes(current.status) || !Number.isInteger(current.draft_id) || !Number.isInteger(current.version)) throw error;
      return current;
    }
  }
  const saveWithRecovery = (write, read, pending) => confirmedAfterFailure(write, read, pending.form_state, false);
  const submitWithRecovery = (write, read, form) => confirmedAfterFailure(write, read, form, true);

  class FormAutosave {
    constructor({ entry, write, read = null, store, remove, changed = () => {} }) {
      this.entry = entry;
      this.write = write; this.store = store; this.remove = remove; this.changed = changed;
      this.read = read;
      this.pending = null; this.timer = null; this.storage = Promise.resolve();
      this.stopped = false;
    }
    persist() {
      const value = structuredClone(this.entry);
      this.storage = this.storage.catch(() => {}).then(() => this.store(value));
      return this.storage;
    }
    update(values) {
      if (this.stopped) return;
      this.entry.latest = structuredClone(values);
      this.persist().catch(() => this.changed("local-error"));
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.flush().catch(() => {}), 600);
    }
    async rememberSubmission(values) {
      this.entry.submission = structuredClone(values);
      await this.persist().catch(() => this.changed("local-error"));
    }
    async reconcile() {
      if (!this.read) return false;
      let current;
      try { current = await this.read(this.entry); } catch (_) { return false; }
      if (!reconcileFormEntry(this.entry, current)) return false;
      await this.persist().catch(() => this.changed("local-error"));
      this.changed("saved");
      return true;
    }
    async flush() {
      clearTimeout(this.timer);
      if (this.pending) { await this.pending; return this.flush(); }
      if (this.stopped) return;
      this.pending = this.run();
      try { await this.pending; } finally { this.pending = null; }
    }
    async run() {
      let reconciled = false;
      if (this.entry.blocked) {
        if (!await this.reconcile()) throw Object.assign(new Error("Сохранённая версия черновика отличается от серверной. Откройте локальную копию или загрузите актуальную версию."), {code: "draft_conflict"});
        reconciled = true;
      }
      while (this.entry.inflight || !sameDraftForm(this.entry.latest, this.entry.saved)) {
        if (this.stopped) return;
        this.changed("saving");
        this.entry.inflight ||= { expected_version: this.entry.version, form_state: structuredClone(this.entry.latest) };
        // Best effort local durability must not prevent online database saves.
        await this.persist().catch(() => {});
        try {
          const draft = await this.write(this.entry, this.entry.inflight);
          this.entry.draft_id = draft.draft_id;
          this.entry.version = draft.version;
          this.entry.saved = this.entry.inflight.form_state;
          this.entry.inflight = null;
          await this.persist().catch(() => {});
        } catch (error) {
          // A failed submit may preserve our own form and advance its version.
          // Rebase only onto a confirmed matching baseline, once per flush.
          if (error.code === "draft_conflict" && !reconciled && await this.reconcile()) {
            reconciled = true;
            continue;
          }
          if (error.code === "draft_conflict" || error.status === 404) this.entry.blocked = true;
          if (Number.isInteger(error.draftId)) {
            this.entry.draft_id = error.draftId;
          }
          await this.persist().catch(() => {});
          this.changed(error.code === "draft_conflict" || error.status === 404 ? "conflict" : "error", error);
          throw error;
        }
      }
      // Keep the stable UUID/version locally until the form is detached. A
      // close/reload between the last keystroke and navigation must still
      // recover the same database draft, never create a second one.
      this.changed("saved");
    }
    async detach() {
      await this.flush();
      await this.storage.catch(() => {});
      await this.remove(this.entry.key).catch(() => {});
      this.stopped = true;
      return this.entry;
    }
    async discard() {
      clearTimeout(this.timer);
      this.stopped = true;
      await this.pending?.catch(() => {});
      await this.storage.catch(() => {});
      await this.remove(this.entry.key).catch(() => {});
    }
  }

  let database;
  function db() {
    database ||= new Promise((resolve, reject) => {
      const request = indexedDB.open("destination-draft-outbox", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("forms", { keyPath: "key" });
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    return database;
  }
  async function transaction(mode, action) {
    const database = await db();
    return new Promise((resolve, reject) => {
      const tx = database.transaction("forms", mode);
      const request = action(tx.objectStore("forms"));
      tx.oncomplete = () => resolve(request?.result);
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
  }
  window.DestinationDrafts = {
    FormAutosave, saveWithRecovery, submitWithRecovery, sameDraftForm, reconcileFormEntry,
    store: value => transaction("readwrite", store => store.put(value)),
    remove: key => transaction("readwrite", store => store.delete(key)),
    list: async scope => (await transaction("readonly", store => store.getAll())).filter(row => row.scope === scope),
  };
})();
