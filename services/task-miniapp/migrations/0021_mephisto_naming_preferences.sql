-- Preserve explicit Source/Approach choices on editable forwarded offers.
-- Existing chat intake uses the empty object and keeps its existing SQL API.
ALTER TABLE ticketing.ticket_drafts
    ADD COLUMN mephisto_naming jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD CONSTRAINT ticket_drafts_mephisto_naming_object_ck
        CHECK (jsonb_typeof(mephisto_naming) = 'object');
