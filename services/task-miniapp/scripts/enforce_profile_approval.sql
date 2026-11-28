-- Apply in one transaction with a temporary approved_profile_input table:
-- (profile_key text, telegram_user_id bigint). No real IDs belong in this file.
-- Administrative SQL only; runtime roles must not maintain the allowlist.
SET LOCAL lock_timeout = '10s';
LOCK TABLE ticketing.memberships IN SHARE ROW EXCLUSIVE MODE;

SET LOCAL ROLE activity_admin;
CREATE TABLE IF NOT EXISTS ticketing.approved_profile_users (
    profile_key text NOT NULL REFERENCES ticketing.bot_profiles(profile_key),
    telegram_user_id bigint NOT NULL CHECK (telegram_user_id > 0),
    PRIMARY KEY (profile_key, telegram_user_id)
);
REVOKE ALL ON ticketing.approved_profile_users FROM PUBLIC, ticketing_writer;
RESET ROLE;

DELETE FROM ticketing.approved_profile_users
WHERE profile_key IN (SELECT DISTINCT profile_key FROM approved_profile_input);
INSERT INTO ticketing.approved_profile_users
SELECT profile_key, telegram_user_id FROM approved_profile_input;

SET LOCAL ROLE activity_admin;
CREATE OR REPLACE FUNCTION ticketing.profile_user_approved(
    p_profile_key text, p_telegram_user_id bigint
) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, ticketing
AS $$
    SELECT EXISTS (
        SELECT 1 FROM ticketing.approved_profile_users
        WHERE profile_key=p_profile_key AND telegram_user_id=p_telegram_user_id
    )
$$;
REVOKE ALL ON FUNCTION ticketing.profile_user_approved(text,bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ticketing.profile_user_approved(text,bigint)
TO ticketing_writer;

CREATE OR REPLACE FUNCTION ticketing.require_profile_approval()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, ticketing
AS $$
BEGIN
    IF NEW.profile_key IN ('kalisto','mephisto') AND NEW.active
       AND NOT EXISTS (
           SELECT 1 FROM ticketing.telegram_users u
           JOIN ticketing.approved_profile_users a
             ON a.telegram_user_id=u.telegram_user_id
            AND a.profile_key=NEW.profile_key
           WHERE u.user_id=NEW.user_id
       ) THEN
        RAISE EXCEPTION 'profile_approval_required' USING ERRCODE='42501';
    END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION ticketing.require_profile_approval() FROM PUBLIC;
DROP TRIGGER IF EXISTS memberships_require_profile_approval ON ticketing.memberships;
CREATE TRIGGER memberships_require_profile_approval
BEFORE INSERT OR UPDATE OF active, profile_key, user_id ON ticketing.memberships
FOR EACH ROW EXECUTE FUNCTION ticketing.require_profile_approval();
RESET ROLE;

UPDATE ticketing.memberships m SET active=false, updated_at=now()
FROM ticketing.telegram_users u
WHERE m.user_id=u.user_id AND m.active
  AND m.profile_key IN (SELECT DISTINCT profile_key FROM approved_profile_input)
  AND NOT EXISTS (
      SELECT 1 FROM ticketing.approved_profile_users a
      WHERE a.profile_key=m.profile_key AND a.telegram_user_id=u.telegram_user_id
  );
DELETE FROM ticketing.miniapp_sessions s USING ticketing.telegram_users u
WHERE s.user_id=u.user_id
  AND s.profile_key IN (SELECT DISTINCT profile_key FROM approved_profile_input)
  AND NOT EXISTS (
      SELECT 1 FROM ticketing.approved_profile_users a
      WHERE a.profile_key=s.profile_key AND a.telegram_user_id=u.telegram_user_id
  );
