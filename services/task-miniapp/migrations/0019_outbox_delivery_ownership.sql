-- Per-attempt ownership and explicit terminal states. No historic delivery is
-- requeued by this migration; application data is left unchanged.
ALTER TABLE ticketing.outbox ADD COLUMN lease_token uuid;
ALTER TABLE ticketing.outbox DROP CONSTRAINT outbox_status_check;
ALTER TABLE ticketing.outbox ADD CONSTRAINT outbox_status_check
    CHECK (status IN ('pending','sending','sent','failed','dead_letter','skipped'));
