-- KFI referral reward review and fulfilment audit.
-- Rewards are not applied automatically to balances or subscriptions. An operator records
-- the external fulfilment reference after completing the reward through the approved process.

ALTER TABLE kfi_referral_redemptions
    ADD COLUMN IF NOT EXISTS reward_issued_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS reward_issued_by UUID,
    ADD COLUMN IF NOT EXISTS reward_fulfillment_reference TEXT,
    ADD COLUMN IF NOT EXISTS reward_review_note TEXT;

CREATE INDEX IF NOT EXISTS idx_kfi_referral_reward_review
    ON kfi_referral_redemptions(status, created_at DESC)
    WHERE status = 'qualified';
