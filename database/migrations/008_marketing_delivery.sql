-- Consent-aware marketing email delivery.
-- Apply after 007_marketing_growth.sql.

ALTER TABLE kfi_email_outbox
    ADD COLUMN IF NOT EXISTS marketing_campaign_id UUID
    REFERENCES kfi_marketing_campaigns(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_kfi_email_outbox_marketing_campaign
    ON kfi_email_outbox(marketing_campaign_id, status, created_at)
    WHERE marketing_campaign_id IS NOT NULL;

-- Marketing email consent is deliberately opt-in. Existing users remain opted out.
UPDATE kfi_marketing_preferences
SET email_marketing_opt_in = FALSE
WHERE email_marketing_opt_in IS NULL;
