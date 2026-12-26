CREATE TABLE IF NOT EXISTS kie_usd_rates (
    effective date PRIMARY KEY,
    usd numeric NOT NULL CHECK(usd>0),
    credits numeric NOT NULL CHECK(credits>0)
);
