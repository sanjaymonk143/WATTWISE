-- ============================================================================
-- WattWise - Home Electricity Usage Tracker
-- PostgreSQL Relational Schema
-- Tables: users (Users), tariff (Tariff), appliances (Appliances),
--         usage_records (UsageRecords)
-- ============================================================================

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
    monthly_budget_kwh NUMERIC(10, 2) NOT NULL DEFAULT 650.00 CHECK (monthly_budget_kwh > 0),
    monthly_budget_amount NUMERIC(10, 2) NOT NULL DEFAULT 130.00 CHECK (monthly_budget_amount > 0),
    timezone VARCHAR(64) NOT NULL DEFAULT 'UTC',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Tariff Table (Configurable user electricity tariff rates)
CREATE TABLE IF NOT EXISTS tariff (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    rate_per_kwh NUMERIC(10, 4) NOT NULL CHECK (rate_per_kwh >= 0),
    fixed_monthly_charge NUMERIC(10, 2) NOT NULL DEFAULT 0.00 CHECK (fixed_monthly_charge >= 0),
    tax_percent NUMERIC(5, 2) NOT NULL DEFAULT 0.00 CHECK (tax_percent >= 0 AND tax_percent <= 100),
    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    effective_from DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_tariff_one_active_per_user
    ON tariff (user_id)
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_tariff_user_id ON tariff (user_id);

-- 3. Appliances Table
CREATE TABLE IF NOT EXISTS appliances (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    category VARCHAR(60) NOT NULL,
    room VARCHAR(60) NOT NULL DEFAULT 'General',
    wattage INTEGER NOT NULL CHECK (wattage > 0 AND wattage <= 100000),
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 1 AND quantity <= 100),
    default_hours_per_day NUMERIC(5, 2) NOT NULL DEFAULT 1.00 CHECK (default_hours_per_day >= 0 AND default_hours_per_day <= 24),
    standby_watts INTEGER NOT NULL DEFAULT 0 CHECK (standby_watts >= 0 AND standby_watts <= 5000),
    efficiency_rating VARCHAR(30) NOT NULL DEFAULT 'Energy Star',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_appliances_user_id ON appliances (user_id);
CREATE INDEX IF NOT EXISTS idx_appliances_user_category ON appliances (user_id, category);

-- 4. UsageRecords Table (Daily appliance consumption logs)
CREATE TABLE IF NOT EXISTS usage_records (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    appliance_id INTEGER NOT NULL REFERENCES appliances(id) ON DELETE CASCADE,
    usage_date DATE NOT NULL,
    hours_used NUMERIC(5, 2) NOT NULL CHECK (hours_used > 0 AND hours_used <= 24),
    quantity_used INTEGER NOT NULL DEFAULT 1 CHECK (quantity_used >= 1 AND quantity_used <= 100),
    wattage_snapshot INTEGER NOT NULL CHECK (wattage_snapshot > 0),
    kwh_consumed NUMERIC(12, 4) NOT NULL CHECK (kwh_consumed >= 0),
    estimated_cost NUMERIC(12, 4) NOT NULL DEFAULT 0.0000 CHECK (estimated_cost >= 0),
    notes VARCHAR(255) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_records_user_date ON usage_records (user_id, usage_date DESC);
CREATE INDEX IF NOT EXISTS idx_usage_records_appliance_date ON usage_records (appliance_id, usage_date DESC);

-- Triggers for updated_at timestamps
DROP TRIGGER IF EXISTS trg_users_updated_at ON users;
CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_tariff_updated_at ON tariff;
CREATE TRIGGER trg_tariff_updated_at
    BEFORE UPDATE ON tariff
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_appliances_updated_at ON appliances;
CREATE TRIGGER trg_appliances_updated_at
    BEFORE UPDATE ON appliances
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_usage_records_updated_at ON usage_records;
CREATE TRIGGER trg_usage_records_updated_at
    BEFORE UPDATE ON usage_records
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
