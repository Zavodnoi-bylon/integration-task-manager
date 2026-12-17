-- Explicit read-only access to an author's tickets. Existing buyer-team links
-- and all mutation/registration policies remain unchanged.
CREATE TABLE ticketing.ticket_author_readers (
    profile_key text NOT NULL CHECK (profile_key='mephisto'),
    reader_user_id bigint NOT NULL,
    author_user_id bigint NOT NULL,
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (profile_key, reader_user_id, author_user_id),
    FOREIGN KEY (profile_key, reader_user_id)
        REFERENCES ticketing.memberships(profile_key, user_id),
    FOREIGN KEY (profile_key, author_user_id)
        REFERENCES ticketing.memberships(profile_key, user_id),
    CHECK (reader_user_id <> author_user_id)
);
REVOKE ALL ON ticketing.ticket_author_readers FROM PUBLIC;
GRANT SELECT ON ticketing.ticket_author_readers TO ticketing_writer;
