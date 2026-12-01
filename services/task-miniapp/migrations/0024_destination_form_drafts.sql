-- UI drafts share the existing private, versioned draft lifecycle. Telegram
-- source evidence and its uniqueness/required-body checks remain intact.
ALTER TABLE ticketing.ticket_drafts
    ADD COLUMN form_id uuid,
    ADD COLUMN form_state jsonb,
    ALTER COLUMN source_chat_id DROP NOT NULL,
    ALTER COLUMN source_message_id DROP NOT NULL,
    DROP CONSTRAINT ticket_drafts_source_body_check,
    DROP CONSTRAINT ticket_drafts_edited_body_check;

ALTER TABLE ticketing.ticket_drafts
    ADD CONSTRAINT ticket_drafts_origin_ck CHECK (
        (form_id IS NULL AND source_chat_id IS NOT NULL
            AND source_message_id IS NOT NULL AND length(btrim(source_body)) > 0)
        OR (form_id IS NOT NULL AND source_chat_id IS NULL
            AND source_message_id IS NULL AND source_body = ''
            AND form_state IS NOT NULL)
    ),
    ADD CONSTRAINT ticket_drafts_form_state_ck CHECK (
        form_state IS NULL OR jsonb_typeof(form_state) = 'object'
    ),
    ADD CONSTRAINT ticket_drafts_form_identity_key
        UNIQUE (profile_key, author_user_id, form_id);
