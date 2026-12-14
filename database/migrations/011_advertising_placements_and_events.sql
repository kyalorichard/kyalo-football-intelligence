-- Extend advert inventory to the placements exposed by the KFI application.
-- Apply after the existing administrator and advertising migrations.

ALTER TABLE kfi_ad_campaigns
    DROP CONSTRAINT IF EXISTS kfi_ad_campaigns_placement_check;

ALTER TABLE kfi_ad_campaigns
    ADD CONSTRAINT kfi_ad_campaigns_placement_check
    CHECK (placement IN (
        'homepage',
        'dashboard',
        'fixtures',
        'predictions',
        'performance',
        'coverage',
        'premium',
        'sidebar'
    ));

-- Event keys make browser retries and repeated visibility callbacks idempotent.
CREATE UNIQUE INDEX IF NOT EXISTS uq_kfi_ad_events_event_key
    ON kfi_ad_events(event_key);
