ALTER TABLE option_contracts DROP COLUMN IF EXISTS expiry_date;
ALTER TABLE option_contracts DROP COLUMN IF EXISTS strike;
ALTER TABLE option_contracts DROP COLUMN IF EXISTS last_seen_at;
ALTER TABLE option_contracts DROP COLUMN IF EXISTS first_seen_at;
ALTER TABLE option_contracts DROP COLUMN IF EXISTS name;
