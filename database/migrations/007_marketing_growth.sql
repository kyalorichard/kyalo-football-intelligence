-- KFI Phase 3 marketing foundation.
-- Marketing contacts are opt-in only. Do not use this table as an unrestricted user export.

CREATE TABLE IF NOT EXISTS kfi_marketing_campaigns (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 160),
    objective TEXT NOT NULL CHECK (objective IN ('acquisition','activation','conversion','retention','referral','brand_awareness')),
    channel TEXT NOT NULL CHECK (channel IN ('email','in_app','push','social','search','affiliate','content','cross_channel')),
    audience_segment TEXT NOT NULL DEFAULT 'all_opted_in'
        CHECK (audience_segment IN ('all_opted_in','free_users','active_subscribers','expired_subscribers','inactive_users','new_registrations','referral_participants')),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','scheduled','active','paused','completed','cancelled')),
    message TEXT,
    landing_url TEXT,
    budget_minor BIGINT CHECK (budget_minor IS NULL OR budget_minor >= 0),
    currency CHAR(3) NOT NULL DEFAULT 'KES',
    starts_at TIMESTAMPTZ,
    ends_at TIMESTAMPTZ,
    created_by UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at)
);
CREATE INDEX IF NOT EXISTS idx_kfi_marketing_campaign_status
    ON kfi_marketing_campaigns(status, starts_at, ends_at);

CREATE TABLE IF NOT EXISTS kfi_marketing_events (
    id BIGSERIAL PRIMARY KEY,
    campaign_id UUID NOT NULL REFERENCES kfi_marketing_campaigns(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL
        CHECK (event_type IN ('sent','delivered','opened','clicked','signup','trial_started','checkout_started','purchase','renewal','unsubscribe')),
    event_key TEXT NOT NULL UNIQUE,
    user_id UUID,
    channel TEXT NOT NULL,
    value_minor BIGINT CHECK (value_minor IS NULL OR value_minor >= 0),
    currency CHAR(3),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_marketing_events_campaign_date
    ON kfi_marketing_events(campaign_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kfi_marketing_events_type_date
    ON kfi_marketing_events(event_type, created_at DESC);

CREATE TABLE IF NOT EXISTS kfi_marketing_preferences (
    user_id UUID PRIMARY KEY,
    email_marketing_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
    push_marketing_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
    in_app_marketing_opt_in BOOLEAN NOT NULL DEFAULT TRUE,
    consent_source TEXT,
    consent_recorded_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kfi_referral_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id UUID NOT NULL,
    code TEXT NOT NULL UNIQUE CHECK (length(code) BETWEEN 4 AND 32),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','expired')),
    reward_type TEXT NOT NULL DEFAULT 'none' CHECK (reward_type IN ('none','discount','membership_days','credit')),
    reward_value INTEGER NOT NULL DEFAULT 0 CHECK (reward_value >= 0),
    max_redemptions INTEGER CHECK (max_redemptions IS NULL OR max_redemptions > 0),
    redemption_count INTEGER NOT NULL DEFAULT 0 CHECK (redemption_count >= 0),
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_referral_owner ON kfi_referral_codes(owner_user_id);

CREATE TABLE IF NOT EXISTS kfi_referral_redemptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    referral_code_id UUID NOT NULL REFERENCES kfi_referral_codes(id),
    referred_user_id UUID NOT NULL,
    qualifying_payment_order_id UUID REFERENCES kfi_payment_orders(id),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','qualified','rewarded','rejected')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(referred_user_id)
);
CREATE INDEX IF NOT EXISTS idx_kfi_referral_redemption_code
    ON kfi_referral_redemptions(referral_code_id, status);
