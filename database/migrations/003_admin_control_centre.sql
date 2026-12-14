-- KFI administrator control centre.
-- Run only after the commercial platform migrations in a dedicated staging database.
-- Bootstrap the first administrator manually using the Supabase Auth UUID:
-- INSERT INTO kfi_admin_users (user_id, role, status) VALUES ('<AUTH-USER-UUID>', 'super_admin', 'active');

CREATE TABLE IF NOT EXISTS kfi_admin_users (
    user_id UUID PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('super_admin', 'operations_admin', 'finance_admin', 'content_admin', 'support_admin')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID
);

CREATE TABLE IF NOT EXISTS kfi_ad_campaigns (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    advertiser TEXT,
    placement TEXT NOT NULL CHECK (placement IN ('homepage', 'dashboard', 'fixtures', 'predictions', 'performance', 'sidebar')),
    format TEXT NOT NULL DEFAULT 'banner' CHECK (format IN ('banner', 'card', 'sponsored_listing', 'text')),
    creative_url TEXT,
    destination_url TEXT,
    headline TEXT NOT NULL,
    body TEXT,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'scheduled', 'active', 'paused', 'completed', 'archived')),
    starts_at TIMESTAMPTZ,
    ends_at TIMESTAMPTZ,
    impressions BIGINT NOT NULL DEFAULT 0,
    clicks BIGINT NOT NULL DEFAULT 0,
    budget_minor BIGINT,
    currency CHAR(3) NOT NULL DEFAULT 'KES',
    created_by UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at)
);
CREATE INDEX IF NOT EXISTS idx_kfi_ad_campaigns_status_dates
    ON kfi_ad_campaigns (status, starts_at, ends_at);

CREATE TABLE IF NOT EXISTS kfi_service_catalog (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL DEFAULT 'platform',
    access_level TEXT NOT NULL DEFAULT 'public' CHECK (access_level IN ('public', 'starter', 'professional', 'vip', 'enterprise', 'admin')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'maintenance')),
    display_order INTEGER NOT NULL DEFAULT 100,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO kfi_service_catalog (service_key, name, description, category, access_level, display_order)
VALUES
 ('fixtures', 'Global fixtures', 'Fixture catalogue and match centre', 'data', 'public', 10),
 ('predictions', 'Prediction centre', 'Standard match probability forecasts', 'intelligence', 'public', 20),
 ('advanced_analysis', 'Advanced analysis', 'Premium match intelligence and detailed markets', 'intelligence', 'professional', 30),
 ('performance', 'Model performance', 'Settled prediction evaluation and diagnostics', 'intelligence', 'public', 40),
 ('api_access', 'Developer API', 'Programmatic access to eligible KFI data services', 'developer', 'enterprise', 50),
 ('research_backtesting', 'Research backtesting', 'Walk-forward model evaluation for eligible members', 'research', 'professional', 60)
ON CONFLICT (service_key) DO NOTHING;

CREATE TABLE IF NOT EXISTS kfi_admin_audit_log (
    id BIGSERIAL PRIMARY KEY,
    actor_user_id UUID NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_admin_audit_created
    ON kfi_admin_audit_log (created_at DESC);
