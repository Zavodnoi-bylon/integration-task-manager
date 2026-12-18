-- UUID, scoped to the bot profile, identifies an AIO advertiser.
-- Existing catalog_key values and all data remain unchanged.
ALTER TABLE ticketing.advertiser_catalog
    DROP CONSTRAINT advertiser_catalog_profile_key_normalized_name_key;

CREATE INDEX advertiser_catalog_name_search
    ON ticketing.advertiser_catalog(profile_key, normalized_name);

CREATE UNIQUE INDEX advertiser_catalog_unbound_name_unique
    ON ticketing.advertiser_catalog(profile_key, normalized_name)
    WHERE aio_uuid IS NULL;
