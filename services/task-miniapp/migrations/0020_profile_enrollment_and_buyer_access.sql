-- Policy is enabled explicitly per profile. Existing users and Kalisto keep
-- their current behavior until an operator applies a reviewed access roster.
ALTER TABLE ticketing.bot_profiles
    ADD COLUMN self_registration_enabled boolean NOT NULL DEFAULT true;
ALTER TABLE ticketing.memberships
    ADD COLUMN access_kind text NOT NULL DEFAULT 'bdm'
        CHECK (access_kind IN ('bdm','buyer')),
    ADD CONSTRAINT memberships_buyer_role_check
        CHECK (access_kind <> 'buyer' OR role = 'client');

-- Read-and-lock helpers keep the application role from acquiring UPDATE rights
-- over the profile policy or supervisor relationships.
CREATE FUNCTION ticketing.profile_registration_open(p_profile_key text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog,ticketing
AS $$
DECLARE v_open boolean;
BEGIN
    SELECT self_registration_enabled INTO v_open FROM ticketing.bot_profiles
    WHERE profile_key=p_profile_key FOR SHARE;
    RETURN COALESCE(v_open,false);
END $$;
REVOKE ALL ON FUNCTION ticketing.profile_registration_open(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ticketing.profile_registration_open(text) TO ticketing_writer;

CREATE FUNCTION ticketing.lock_buyer_team_link(p_profile_key text,p_supervisor_id bigint,p_buyer_id bigint)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog,ticketing
AS $$
BEGIN
    PERFORM 1 FROM ticketing.supervisor_subordinates ss
    JOIN ticketing.memberships lead ON lead.profile_key=ss.profile_key AND lead.user_id=ss.supervisor_user_id
    JOIN ticketing.memberships buyer ON buyer.profile_key=ss.profile_key AND buyer.user_id=ss.subordinate_user_id
    WHERE ss.profile_key=p_profile_key AND p_profile_key='mephisto'
      AND ss.supervisor_user_id=p_supervisor_id AND ss.subordinate_user_id=p_buyer_id
      AND ss.active AND lead.active AND lead.role='supervisor'
      AND buyer.active AND buyer.access_kind='buyer'
    FOR SHARE OF ss,lead,buyer;
    RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION ticketing.lock_buyer_team_link(text,bigint,bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ticketing.lock_buyer_team_link(text,bigint,bigint) TO ticketing_writer;

CREATE OR REPLACE FUNCTION ticketing.register_member(
    p_profile_key text, p_telegram_user_id bigint, p_username text,
    p_display_name text, p_role text, p_seen_at timestamptz
) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, ticketing
AS $$
DECLARE v_user_id bigint;
BEGIN
    IF p_role NOT IN ('admin','technician','supervisor','client') THEN
        RAISE EXCEPTION 'invalid_membership_role';
    END IF;
    -- Hold the profile policy through registration so closing enrollment cannot
    -- race an absent-membership INSERT. No identity row is created on denial.
    PERFORM 1 FROM ticketing.bot_profiles p
    WHERE p.profile_key=p_profile_key
      AND (p.self_registration_enabled OR EXISTS (
          SELECT 1 FROM ticketing.memberships m
          JOIN ticketing.telegram_users u USING(user_id)
          WHERE m.profile_key=p_profile_key AND u.telegram_user_id=p_telegram_user_id
      )) FOR SHARE OF p;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'self_registration_disabled' USING ERRCODE='42501';
    END IF;
    INSERT INTO ticketing.telegram_users (
        telegram_user_id,username,display_name,first_seen_at,last_seen_at
    ) VALUES (p_telegram_user_id,NULLIF(p_username,''),p_display_name,p_seen_at,p_seen_at)
    ON CONFLICT (telegram_user_id) DO UPDATE SET
        username=EXCLUDED.username,display_name=EXCLUDED.display_name,
        last_seen_at=GREATEST(ticketing.telegram_users.last_seen_at,EXCLUDED.last_seen_at)
    RETURNING user_id INTO v_user_id;
    INSERT INTO ticketing.memberships(profile_key,user_id,role,joined_at,updated_at)
    VALUES(p_profile_key,v_user_id,p_role,p_seen_at,now())
    ON CONFLICT (profile_key,user_id) DO UPDATE SET
        role=CASE
            WHEN NOT ticketing.memberships.active THEN ticketing.memberships.role
            WHEN EXCLUDED.role IN ('admin','technician') THEN EXCLUDED.role
            WHEN ticketing.memberships.role='supervisor' THEN 'supervisor'
            ELSE EXCLUDED.role END,
        updated_at=now();
    RETURN v_user_id;
END $$;

CREATE OR REPLACE FUNCTION ticketing.validate_supervisor_subordinate()
RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog,ticketing
AS $$
DECLARE v_role text;
BEGIN
    -- Roster reconciliation must be able to deactivate links whose members
    -- were already revoked. Kalisto's existing validation is unchanged.
    IF NEW.profile_key='mephisto' AND NOT NEW.active THEN
        NEW.updated_at := now();
        RETURN NEW;
    END IF;
    SELECT role INTO STRICT v_role FROM ticketing.memberships
    WHERE profile_key=NEW.profile_key AND user_id=NEW.supervisor_user_id AND active;
    IF v_role<>'supervisor' THEN RAISE EXCEPTION 'supervisor_membership_required'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM ticketing.memberships WHERE profile_key=NEW.profile_key
          AND user_id=NEW.subordinate_user_id AND active
          AND (NEW.profile_key<>'mephisto' OR access_kind='buyer')
    ) THEN RAISE EXCEPTION 'active_subordinate_membership_required'; END IF;
    NEW.updated_at := now();
    RETURN NEW;
END $$;
