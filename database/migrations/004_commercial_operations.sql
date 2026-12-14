-- KFI commercial operations extension; apply after migrations 001-003 in staging.
CREATE TABLE IF NOT EXISTS kfi_advertiser_invoices (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), invoice_number TEXT NOT NULL UNIQUE,
 campaign_id UUID REFERENCES kfi_ad_campaigns(id) ON DELETE SET NULL,
 advertiser TEXT NOT NULL, description TEXT NOT NULL, amount_minor BIGINT NOT NULL CHECK(amount_minor>0),
 currency CHAR(3) NOT NULL DEFAULT 'KES',
 status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','issued','paid','void','overdue')),
 issued_at TIMESTAMPTZ, due_at TIMESTAMPTZ, paid_at TIMESTAMPTZ, payment_reference TEXT, notes TEXT,
 created_by UUID NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_advertiser_invoices_status_date ON kfi_advertiser_invoices(status,created_at DESC);
CREATE TABLE IF NOT EXISTS kfi_support_tickets (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), ticket_number TEXT NOT NULL UNIQUE, user_id UUID NOT NULL,
 subject TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'general' CHECK(category IN ('general','account','subscription','payment','technical','prediction')),
 priority TEXT NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high','urgent')),
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','in_progress','waiting_customer','resolved','closed')),
 assigned_to UUID, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), resolved_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_kfi_support_tickets_queue ON kfi_support_tickets(status,priority,updated_at DESC);
CREATE TABLE IF NOT EXISTS kfi_support_messages (
 id BIGSERIAL PRIMARY KEY, ticket_id UUID NOT NULL REFERENCES kfi_support_tickets(id) ON DELETE CASCADE,
 author_user_id UUID NOT NULL, author_role TEXT NOT NULL CHECK(author_role IN ('customer','admin')),
 message TEXT NOT NULL CHECK(length(message) BETWEEN 1 AND 10000), created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kfi_support_messages_ticket ON kfi_support_messages(ticket_id,created_at);
CREATE TABLE IF NOT EXISTS kfi_platform_settings (
 setting_key TEXT PRIMARY KEY, setting_value JSONB NOT NULL DEFAULT '{}'::jsonb, description TEXT NOT NULL DEFAULT '',
 is_sensitive BOOLEAN NOT NULL DEFAULT FALSE, updated_by UUID, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
INSERT INTO kfi_platform_settings(setting_key,setting_value,description) VALUES
 ('maintenance_mode','false'::jsonb,'Platform maintenance mode flag'),
 ('support_contact','{"email":"support@example.com"}'::jsonb,'Public support contact details'),
 ('advertising_enabled','true'::jsonb,'Public advert delivery toggle'),
 ('default_currency','"KES"'::jsonb,'Default display currency')
ON CONFLICT(setting_key) DO NOTHING;
