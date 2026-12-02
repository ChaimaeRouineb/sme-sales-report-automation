-- Reporting database (SQLite). Rebuilt from the raw files on every run, so a run is repeatable.

CREATE TABLE dim_product (
    product_code   TEXT PRIMARY KEY,
    product_name   TEXT NOT NULL,
    category       TEXT NOT NULL,
    list_price_mad REAL NOT NULL CHECK (list_price_mad > 0)
);

CREATE TABLE dim_branch (
    city TEXT PRIMARY KEY
);

CREATE TABLE fact_sales (
    sale_id      INTEGER PRIMARY KEY,
    sale_date    TEXT NOT NULL,              -- ISO date
    month        TEXT NOT NULL,              -- YYYY-MM
    invoice      TEXT NOT NULL,
    customer     TEXT NOT NULL,
    city         TEXT NOT NULL REFERENCES dim_branch (city),
    product_code TEXT NOT NULL REFERENCES dim_product (product_code),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   REAL NOT NULL CHECK (unit_price > 0),
    amount       REAL NOT NULL,
    payment      TEXT NOT NULL,
    source_file  TEXT NOT NULL,
    source_row   INTEGER NOT NULL,
    UNIQUE (invoice, product_code, quantity, unit_price, sale_date)
);
CREATE INDEX ix_sales_month ON fact_sales (month);
CREATE INDEX ix_sales_city ON fact_sales (city);

CREATE TABLE sales_target (
    month      TEXT NOT NULL,
    city       TEXT NOT NULL REFERENCES dim_branch (city),
    target_mad REAL NOT NULL,
    PRIMARY KEY (month, city)
);

CREATE TABLE dq_issue (
    file      TEXT NOT NULL,
    row       INTEGER NOT NULL,
    rule      TEXT NOT NULL,
    action    TEXT NOT NULL CHECK (action IN ('rejected', 'fixed', 'standardised')),
    field     TEXT NOT NULL,
    raw_value TEXT,
    detail    TEXT
);

CREATE TABLE run_log (
    run_at        TEXT NOT NULL,
    files_read    INTEGER NOT NULL,
    rows_read     INTEGER NOT NULL,
    rows_loaded   INTEGER NOT NULL,
    rows_rejected INTEGER NOT NULL
);
