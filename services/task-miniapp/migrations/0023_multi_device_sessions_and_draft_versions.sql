ALTER TABLE ticketing.miniapp_sessions DROP CONSTRAINT miniapp_sessions_profile_key_user_id_key;
CREATE INDEX miniapp_sessions_identity_idx ON ticketing.miniapp_sessions(profile_key,user_id);
ALTER TABLE ticketing.ticket_drafts ADD COLUMN version bigint NOT NULL DEFAULT 1 CHECK (version>0);
CREATE FUNCTION ticketing.bump_ticket_draft_version() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,ticketing AS $$
BEGIN
    NEW.version := OLD.version+1;
    RETURN NEW;
END $$;
CREATE TRIGGER ticket_draft_version BEFORE UPDATE ON ticketing.ticket_drafts
FOR EACH ROW EXECUTE FUNCTION ticketing.bump_ticket_draft_version();
