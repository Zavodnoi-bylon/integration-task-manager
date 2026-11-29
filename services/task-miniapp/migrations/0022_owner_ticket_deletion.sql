-- Owner-only deletion with a private, atomic recovery snapshot. No broad DELETE grant.
CREATE TABLE ticketing.deleted_ticket_archives (
    ticket_id bigint PRIMARY KEY,
    profile_key text NOT NULL REFERENCES ticketing.bot_profiles(profile_key),
    ticket_number bigint NOT NULL,
    deleted_by_telegram_user_id bigint NOT NULL CHECK (deleted_by_telegram_user_id = 8989453853),
    request_uuid uuid NOT NULL,
    deleted_at timestamptz NOT NULL DEFAULT now(),
    aggregate jsonb NOT NULL CHECK (jsonb_typeof(aggregate) = 'object'),
    UNIQUE (profile_key, request_uuid)
);
REVOKE ALL ON ticketing.deleted_ticket_archives FROM PUBLIC, ticketing_writer;

CREATE FUNCTION ticketing.delete_ticket_as_owner(
    p_profile_key text, p_telegram_user_id bigint, p_ticket_id bigint,
    p_ticket_number bigint, p_request_uuid uuid
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, ticketing
AS $$
DECLARE
    v_ticket ticketing.tickets%ROWTYPE;
    v_archive ticketing.deleted_ticket_archives%ROWTYPE;
    v_snapshot jsonb;
BEGIN
    IF p_telegram_user_id IS DISTINCT FROM 8989453853::bigint
       OR p_profile_key NOT IN ('kalisto', 'mephisto') THEN
        RAISE EXCEPTION 'ticket_delete_forbidden';
    END IF;
    PERFORM 1 FROM ticketing.memberships m
    JOIN ticketing.telegram_users u USING (user_id)
    WHERE m.profile_key=p_profile_key AND m.active
      AND u.telegram_user_id=p_telegram_user_id FOR SHARE OF m;
    IF NOT FOUND THEN RAISE EXCEPTION 'ticket_delete_forbidden'; END IF;
    IF p_ticket_id IS NULL OR p_ticket_id<=0 OR p_ticket_number IS NULL
       OR p_ticket_number<=0 OR p_request_uuid IS NULL THEN
        RAISE EXCEPTION 'ticket_delete_not_found';
    END IF;
    PERFORM set_config('lock_timeout', '5s', true);
    PERFORM pg_advisory_xact_lock(hashtextextended('ticket-delete-request:' || p_profile_key || ':' || p_request_uuid::text,0));
    PERFORM pg_advisory_xact_lock(hashtextextended('ticket-delete:' || p_profile_key || ':' || p_ticket_id::text,0));
    SELECT * INTO v_archive FROM ticketing.deleted_ticket_archives
    WHERE profile_key=p_profile_key AND request_uuid=p_request_uuid;
    IF FOUND AND (v_archive.ticket_id<>p_ticket_id OR v_archive.ticket_number<>p_ticket_number) THEN
        RAISE EXCEPTION 'ticket_delete_idempotency_conflict';
    END IF;
    SELECT * INTO v_archive FROM ticketing.deleted_ticket_archives
    WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    IF FOUND THEN
        IF v_archive.ticket_number<>p_ticket_number THEN RAISE EXCEPTION 'ticket_delete_number_mismatch'; END IF;
        RETURN jsonb_build_object('ticket_id',p_ticket_id,'ticket_number',p_ticket_number,'replayed',true);
    END IF;
    SELECT * INTO v_ticket FROM ticketing.tickets
    WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'ticket_delete_not_found'; END IF;
    IF v_ticket.ticket_number<>p_ticket_number THEN RAISE EXCEPTION 'ticket_delete_number_mismatch'; END IF;
    -- Serialize with outbox claims; never delete a notification being delivered.
    PERFORM 1 FROM ticketing.outbox WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key
    ORDER BY outbox_id FOR UPDATE;
    IF EXISTS (SELECT 1 FROM ticketing.outbox WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key
               AND status='sending' AND (lease_expires_at IS NULL OR lease_expires_at>now())) THEN
        RAISE EXCEPTION 'ticket_delete_delivery_busy';
    END IF;
    -- Submitted drafts retain intake identity and become cancelled, preventing resurrection.
    PERFORM 1 FROM ticketing.ticket_drafts WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key FOR UPDATE;
    SELECT jsonb_build_object(
        'tickets',jsonb_build_array(to_jsonb(v_ticket)),
        'ticket_messages',COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM ticketing.ticket_messages t WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key),'[]'::jsonb),
        'ticket_events',COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM ticketing.ticket_events t WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key),'[]'::jsonb),
        'outbox',COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM ticketing.outbox t WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key),'[]'::jsonb),
        'destination_requests',COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM ticketing.destination_requests t WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key),'[]'::jsonb),
        'destination_results',COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM ticketing.destination_results t WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key),'[]'::jsonb),
        'ticket_buying_flags',COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM ticketing.ticket_buying_flags t WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key),'[]'::jsonb),
        'ticket_drafts',COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM ticketing.ticket_drafts t WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key),'[]'::jsonb),
        'ticket_attachments',COALESCE((SELECT jsonb_agg(to_jsonb(a)) FROM ticketing.ticket_attachments a JOIN ticketing.ticket_messages m USING(message_id) WHERE m.ticket_id=p_ticket_id AND m.profile_key=p_profile_key),'[]'::jsonb)
    ) INTO v_snapshot;
    INSERT INTO ticketing.deleted_ticket_archives(ticket_id,profile_key,ticket_number,deleted_by_telegram_user_id,request_uuid,aggregate)
    VALUES (p_ticket_id,p_profile_key,p_ticket_number,p_telegram_user_id,p_request_uuid,v_snapshot);
    UPDATE ticketing.ticket_drafts SET status='cancelled',ticket_id=NULL,submitted_at=NULL,
        cancelled_at=now(),updated_at=now() WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    DELETE FROM ticketing.outbox WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    DELETE FROM ticketing.ticket_events WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    DELETE FROM ticketing.ticket_attachments a USING ticketing.ticket_messages m
    WHERE a.message_id=m.message_id AND m.ticket_id=p_ticket_id AND m.profile_key=p_profile_key;
    DELETE FROM ticketing.ticket_messages WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    DELETE FROM ticketing.destination_requests WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    DELETE FROM ticketing.destination_results WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    DELETE FROM ticketing.ticket_buying_flags WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    DELETE FROM ticketing.tickets WHERE ticket_id=p_ticket_id AND profile_key=p_profile_key;
    RETURN jsonb_build_object('ticket_id',p_ticket_id,'ticket_number',p_ticket_number,'replayed',false);
END $$;
REVOKE ALL ON FUNCTION ticketing.delete_ticket_as_owner(text,bigint,bigint,bigint,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ticketing.delete_ticket_as_owner(text,bigint,bigint,bigint,uuid) TO ticketing_writer;
