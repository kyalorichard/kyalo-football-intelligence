-- KFI customer in-app notifications; apply after migrations 001-004.
CREATE TABLE IF NOT EXISTS kfi_notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    notification_type TEXT NOT NULL CHECK (notification_type IN (
        'payment_confirmed', 'subscription_expiry', 'subscription_renewal', 'support_reply', 'system'
    )),
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 160),
    message TEXT NOT NULL CHECK (length(message) BETWEEN 1 AND 1000),
    href TEXT NOT NULL DEFAULT '/account',
    event_key TEXT NOT NULL UNIQUE,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_kfi_notifications_user_unread
    ON kfi_notifications(user_id, is_read, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kfi_notifications_user_created
    ON kfi_notifications(user_id, created_at DESC);
