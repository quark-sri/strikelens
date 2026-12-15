-- Market intelligence store (data-model.md). Schema version 1.
-- No SQL time defaults: the Clock port gives each time stamp.
-- Result tables have the key (data_date, config_version, revision) plus their own key parts.

CREATE TABLE schema_meta (version INTEGER NOT NULL);
CREATE TABLE intel_run (
    run_id VARCHAR PRIMARY KEY,
    kind VARCHAR NOT NULL CHECK (kind IN
        ('marketdata_refresh', 'sources_refresh', 'analysis', 'history_build', 'brief')),
    trigger VARCHAR NOT NULL CHECK (trigger IN ('schedule', 'schedule_catch_up', 'manual')),
    config_version VARCHAR NOT NULL,
    data_date DATE,
    started_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    result VARCHAR CHECK (result IS NULL OR result IN
        ('ok', 'partial', 'failed', 'no_change', 'market_closed', 'timed_out')),
    counts JSON
);

CREATE TABLE snapshot (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    input_fingerprint VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    source_as_of TIMESTAMPTZ NOT NULL,
    macro_point_in_time BOOLEAN NOT NULL,
    sections JSON NOT NULL,
    notices JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision)
);

CREATE TABLE regime (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    trend_state VARCHAR NOT NULL CHECK (trend_state IN ('uptrend', 'sideways', 'downtrend')),
    trend_pending VARCHAR CHECK (trend_pending IS NULL OR trend_pending IN
        ('uptrend', 'sideways', 'downtrend')),
    trend_pending_count INTEGER NOT NULL,
    vol_state VARCHAR NOT NULL CHECK (vol_state IN ('low', 'normal', 'high')),
    vol_pending VARCHAR CHECK (vol_pending IS NULL OR vol_pending IN ('low', 'normal', 'high')),
    vol_pending_count INTEGER NOT NULL,
    regime_start DATE NOT NULL,
    stale BOOLEAN NOT NULL,
    inputs JSON NOT NULL,
    reasons JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision)
);

CREATE TABLE regime_change (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    old_regime VARCHAR NOT NULL,
    new_regime VARCHAR NOT NULL,
    reasons JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision)
);

CREATE TABLE breadth (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    index_code VARCHAR NOT NULL,
    members INTEGER NOT NULL,
    covered INTEGER NOT NULL,
    coverage DOUBLE NOT NULL,
    advancing INTEGER NOT NULL,
    declining INTEGER NOT NULL,
    unchanged INTEGER NOT NULL,
    left_out_no_prev INTEGER NOT NULL,
    net_advances INTEGER NOT NULL,
    ad_line BIGINT,
    pct_above_20 DOUBLE,
    pct_above_50 DOUBLE,
    pct_above_200 DOUBLE,
    left_out_20 INTEGER NOT NULL,
    left_out_50 INTEGER NOT NULL,
    left_out_200 INTEGER NOT NULL,
    new_highs INTEGER NOT NULL,
    new_lows INTEGER NOT NULL,
    left_out_52w INTEGER NOT NULL,
    incomplete BOOLEAN NOT NULL,
    notices JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision, index_code)
);

CREATE TABLE rotation_rank (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    group_kind VARCHAR NOT NULL CHECK (group_kind IN ('sector', 'industry')),
    symbol VARCHAR NOT NULL,
    rs_by_period JSON NOT NULL,
    weights_used JSON NOT NULL,
    periods_left_out JSON NOT NULL,
    rs_score DOUBLE,
    rs_momentum DOUBLE,
    rank INTEGER,
    rank_change INTEGER,
    quadrant VARCHAR CHECK (quadrant IS NULL OR quadrant IN
        ('leading', 'weakening', 'lagging', 'improving')),
    PRIMARY KEY (data_date, config_version, revision, group_kind, symbol)
);

CREATE TABLE cross_asset_signal (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    asset VARCHAR NOT NULL,
    instrument VARCHAR NOT NULL,
    value DECIMAL(18,6),
    trend_state VARCHAR CHECK (trend_state IS NULL OR trend_state IN
        ('uptrend', 'sideways', 'downtrend')),
    change_by_period JSON NOT NULL,
    value_date DATE,
    notices JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision, asset)
);

CREATE TABLE macro_view (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    item VARCHAR NOT NULL,
    value DECIMAL(18,6),
    value_date DATE,
    release_date DATE,
    change DECIMAL(18,6),
    inverted BOOLEAN,
    inverted_sessions INTEGER,
    below_zero_count INTEGER,
    notices JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision, item)
);

CREATE TABLE sentiment_reading (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    vix_9d DECIMAL(18,6),
    vix_30d DECIMAL(18,6),
    vix_3m DECIMAL(18,6),
    vix_6m DECIMAL(18,6),
    term_state VARCHAR NOT NULL CHECK (term_state IN
        ('contango', 'backwardation', 'not_available')),
    vix_ratio_30d_3m DOUBLE,
    vix_pct DOUBLE,
    pc_ratio DECIMAL(18,6),
    pc_ma10 DOUBLE,
    pc_pct DOUBLE,
    flags JSON NOT NULL,
    notices JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision)
);

CREATE TABLE risk_posture (
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    result VARCHAR NOT NULL CHECK (result IN
        ('risk_on', 'neutral', 'risk_off', 'not_available')),
    total INTEGER,
    votes JSON NOT NULL,
    missing_inputs JSON NOT NULL,
    PRIMARY KEY (data_date, config_version, revision)
);

CREATE TABLE macro_observation (
    series_id VARCHAR NOT NULL,
    period_date DATE NOT NULL,
    realtime_start DATE NOT NULL,
    realtime_end DATE,
    value DECIMAL(18,6),
    source VARCHAR NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (series_id, period_date, realtime_start)
);

CREATE TABLE macro_event (
    event_id VARCHAR PRIMARY KEY,
    kind VARCHAR NOT NULL CHECK (kind IN ('fed_meeting', 'release')),
    series_id VARCHAR,
    event_date DATE NOT NULL,
    event_time_utc TIMESTAMPTZ,
    scheduled BOOLEAN NOT NULL,
    status VARCHAR NOT NULL CHECK (status IN ('scheduled', 'released', 'delayed')),
    source VARCHAR NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE vix_value (
    index_code VARCHAR NOT NULL,
    session_date DATE NOT NULL,
    close DECIMAL(18,6) NOT NULL,
    source VARCHAR NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (index_code, session_date)
);

CREATE TABLE putcall_value (
    session_date DATE PRIMARY KEY,
    equity_pc_ratio DECIMAL(18,6) NOT NULL,
    source VARCHAR NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE brief (
    brief_day DATE NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    data_date DATE NOT NULL,
    config_version VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    written_at TIMESTAMPTZ NOT NULL,
    late BOOLEAN NOT NULL,
    stale BOOLEAN NOT NULL,
    missing_data_date DATE,
    content VARCHAR NOT NULL,
    word_count INTEGER NOT NULL,
    PRIMARY KEY (brief_day, version)
);

-- Last statement: a half applied schema has no version row.
INSERT INTO schema_meta VALUES (1);
