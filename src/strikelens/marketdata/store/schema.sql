-- Market data store (data-model.md). Schema version 1.
-- Links to security(sid) are checked in the repositories: DuckDB limits updates on tables
-- that foreign keys reference.
-- Price and OHLC rules are quality checks, not constraints: a bad bar is stored with
-- quality_status 'quarantined' (data-model.md daily_bar, FR-027).

CREATE TYPE security_type AS ENUM ('stock', 'etf');
CREATE TYPE history_status AS ENUM ('complete', 'partial', 'not_available');
CREATE TYPE quality_status AS ENUM ('clean', 'confirmed_large_move', 'quarantined', 'accepted_by_owner');
CREATE TYPE bar_interval AS ENUM ('5m', '1h');
CREATE TYPE action_type AS ENUM ('split', 'reverse_split', 'cash_dividend', 'special_dividend',
    'spin_off', 'ticker_change', 'merger', 'delisting');
CREATE TYPE index_code AS ENUM ('SP500', 'NDX', 'R1000');
CREATE TYPE coverage_method AS ENUM ('change_list', 'snapshots');
CREATE TYPE item_target AS ENUM ('daily_bar', 'intraday_bar', 'corporate_action', 'membership');
CREATE TYPE item_severity AS ENUM ('quarantine', 'gap', 'warning');
CREATE TYPE item_status AS ENUM ('open', 'accepted', 'replaced', 'closed');
CREATE TYPE run_type AS ENUM ('backfill', 'refresh', 'intraday_refresh', 'membership', 'quality');
CREATE TYPE run_result AS ENUM ('running', 'succeeded', 'partial', 'failed', 'no_new_data',
    'market_closed');

CREATE SEQUENCE security_sid START 1;
CREATE SEQUENCE revision_seq START 1;
CREATE SEQUENCE action_seq START 1;
CREATE SEQUENCE item_seq START 1;

-- 1. security
CREATE TABLE security (
    sid            INTEGER PRIMARY KEY DEFAULT nextval('security_sid'),
    security_type  security_type NOT NULL,
    name           VARCHAR NOT NULL,
    exchange       VARCHAR,
    listed_on      DATE,
    delisted_on    DATE,
    history_status history_status NOT NULL DEFAULT 'partial',
    external_ids   JSON,
    source         VARCHAR NOT NULL,
    retrieved_at   TIMESTAMPTZ NOT NULL
);

-- 2. ticker_history (no overlap: checked in the repository, data-model.md rule)
CREATE TABLE ticker_history (
    sid          INTEGER NOT NULL,
    ticker       VARCHAR NOT NULL CHECK (ticker = upper(ticker)),
    valid_from   DATE NOT NULL,
    valid_to     DATE,
    source       VARCHAR NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (ticker, valid_from),
    CHECK (valid_to IS NULL OR valid_to > valid_from)
);

-- 3. daily_bar
CREATE TABLE daily_bar (
    sid            INTEGER NOT NULL,
    session_date   DATE NOT NULL,
    open           DECIMAL(18, 4) NOT NULL,
    high           DECIMAL(18, 4) NOT NULL,
    low            DECIMAL(18, 4) NOT NULL,
    close          DECIMAL(18, 4) NOT NULL,
    volume         BIGINT NOT NULL,
    source         VARCHAR NOT NULL,
    retrieved_at   TIMESTAMPTZ NOT NULL,
    quality_status quality_status NOT NULL DEFAULT 'clean',
    quality_note   VARCHAR,
    run_id         VARCHAR,
    PRIMARY KEY (sid, session_date)
);

-- 4. intraday_bar
CREATE TABLE intraday_bar (
    sid            INTEGER NOT NULL,
    interval       bar_interval NOT NULL,
    start_utc      TIMESTAMPTZ NOT NULL,
    open           DECIMAL(18, 4) NOT NULL,
    high           DECIMAL(18, 4) NOT NULL,
    low            DECIMAL(18, 4) NOT NULL,
    close          DECIMAL(18, 4) NOT NULL,
    volume         BIGINT NOT NULL,
    source         VARCHAR NOT NULL,
    retrieved_at   TIMESTAMPTZ NOT NULL,
    quality_status quality_status NOT NULL DEFAULT 'clean',
    quality_note   VARCHAR,
    run_id         VARCHAR,
    PRIMARY KEY (sid, interval, start_utc)
);

-- 5. bar_revision
CREATE TABLE bar_revision (
    revision_id  INTEGER PRIMARY KEY DEFAULT nextval('revision_seq'),
    sid          INTEGER NOT NULL,
    session_date DATE,
    interval     bar_interval,
    start_utc    TIMESTAMPTZ,
    old_values   JSON NOT NULL,
    new_values   JSON NOT NULL,
    changed_at   TIMESTAMPTZ NOT NULL,
    run_id       VARCHAR,
    CHECK (session_date IS NOT NULL OR (interval IS NOT NULL AND start_utc IS NOT NULL))
);

-- 6. corporate_action
CREATE TABLE corporate_action (
    action_id    INTEGER PRIMARY KEY DEFAULT nextval('action_seq'),
    sid          INTEGER NOT NULL,
    action_type  action_type NOT NULL,
    ex_date      DATE NOT NULL,
    announced_on DATE,
    split_from   INTEGER CHECK (split_from IS NULL OR split_from > 0),
    split_to     INTEGER CHECK (split_to IS NULL OR split_to > 0),
    cash_amount  DECIMAL(18, 6) CHECK (cash_amount IS NULL OR cash_amount > 0),
    related_sid  INTEGER,
    needs_review BOOLEAN NOT NULL DEFAULT FALSE,
    known_at     TIMESTAMPTZ NOT NULL,
    source       VARCHAR NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    run_id       VARCHAR,
    UNIQUE (sid, action_type, ex_date)
);

-- 7. index_membership
CREATE TABLE index_membership (
    index_code   index_code NOT NULL,
    sid          INTEGER NOT NULL,
    start_date   DATE NOT NULL,
    end_date     DATE,
    source       VARCHAR NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (index_code, sid, start_date),
    CHECK (end_date IS NULL OR end_date > start_date)
);

-- 8. index_history_coverage
CREATE TABLE index_history_coverage (
    index_code        index_code PRIMARY KEY,
    full_history_from DATE NOT NULL,
    method            coverage_method NOT NULL,
    updated_at        TIMESTAMPTZ NOT NULL
);

-- 9. membership_snapshot
CREATE TABLE membership_snapshot (
    index_code    index_code NOT NULL,
    snapshot_date DATE NOT NULL,
    tickers       JSON NOT NULL,
    source        VARCHAR NOT NULL,
    retrieved_at  TIMESTAMPTZ NOT NULL,
    run_id        VARCHAR,
    PRIMARY KEY (index_code, snapshot_date)
);

-- 10. quality_item
CREATE TABLE quality_item (
    item_id       INTEGER PRIMARY KEY DEFAULT nextval('item_seq'),
    sid           INTEGER,
    target        item_target NOT NULL,
    target_key    JSON NOT NULL,
    check_name    VARCHAR NOT NULL,
    severity      item_severity NOT NULL,
    reason        VARCHAR NOT NULL,
    "values"      JSON,
    found_at      TIMESTAMPTZ NOT NULL,
    run_id        VARCHAR,
    status        item_status NOT NULL DEFAULT 'open',
    decided_by    VARCHAR,
    decided_at    TIMESTAMPTZ,
    decision_note VARCHAR,
    CHECK (status NOT IN ('accepted', 'replaced')
           OR (decided_by IS NOT NULL AND decided_at IS NOT NULL AND decision_note IS NOT NULL))
);

-- 11. ingestion_run
CREATE TABLE ingestion_run (
    run_id         VARCHAR PRIMARY KEY,
    run_type       run_type NOT NULL,
    config_version VARCHAR NOT NULL,
    started_at     TIMESTAMPTZ NOT NULL,
    ended_at       TIMESTAMPTZ,
    result         run_result NOT NULL DEFAULT 'running',
    data_date      DATE,
    counts         JSON,
    checkpoint     JSON,
    error          VARCHAR
);

CREATE TABLE schema_meta (version INTEGER NOT NULL);
INSERT INTO schema_meta VALUES (1);
