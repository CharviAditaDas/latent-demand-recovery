-- 001_init: compact application-serving schema for Neon PostgreSQL (free tier).
-- No raw hourly observations are stored. The research engine writes validated compact results.
-- Units are normalized; economic values are relative and counterfactual (never currency).

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     text PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    user_id      serial PRIMARY KEY,
    username     text NOT NULL UNIQUE,
    display_name text,
    role         text NOT NULL DEFAULT 'manager' CHECK (role IN ('manager', 'analyst', 'admin')),
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS stores (
    store_id bigint PRIMARY KEY,
    city_id  integer NOT NULL
);

CREATE TABLE IF NOT EXISTS skus (
    product_id          bigint PRIMARY KEY,
    management_group_id integer NOT NULL,
    first_category_id   integer NOT NULL,
    second_category_id  integer NOT NULL,
    third_category_id   integer NOT NULL
);

CREATE TABLE IF NOT EXISTS store_skus (
    store_id                 bigint  NOT NULL REFERENCES stores (store_id),
    product_id               bigint  NOT NULL REFERENCES skus (product_id),
    volume_tier              text    NOT NULL CHECK (volume_tier IN ('A', 'B', 'C')),
    stockout_tier            text    NOT NULL CHECK (stockout_tier IN ('Low', 'Medium', 'High')),
    trn_total_sales          real,
    trn_stockout_share       real,
    trn_observable_day_share real,
    dvs                      real,
    dvs_instock_hours        integer,
    dvs_valid_hours          integer,
    observed_total_0_89      real,
    recovered_total_0_89     real,
    recovery_gap_share       real,
    censored_days_0_89       integer,
    median_relative_uncertainty real,
    recovery_confidence      text CHECK (recovery_confidence IN ('HIGH', 'MEDIUM', 'LOW', 'NOT_NEEDED')),
    PRIMARY KEY (store_id, product_id)
);
CREATE INDEX IF NOT EXISTS ix_store_skus_tiers ON store_skus (volume_tier, stockout_tier);

CREATE TABLE IF NOT EXISTS cohorts (
    cohort_id              text PRIMARY KEY,
    cohort_hash            text NOT NULL,
    cohort_version         text NOT NULL,
    n_series               integer NOT NULL,
    population_eligible    integer NOT NULL,
    dataset_revision       text NOT NULL,
    dataset_sha256_train   text NOT NULL,
    dataset_sha256_eval    text NOT NULL,
    seed                   integer NOT NULL,
    selection_rule         text NOT NULL,
    selection_timestamp    timestamptz NOT NULL,
    code_commit            text NOT NULL
);

CREATE TABLE IF NOT EXISTS cohort_members (
    cohort_id     text   NOT NULL REFERENCES cohorts (cohort_id),
    store_id      bigint NOT NULL,
    product_id    bigint NOT NULL,
    design_weight real   NOT NULL,
    PRIMARY KEY (cohort_id, store_id, product_id),
    FOREIGN KEY (store_id, product_id) REFERENCES store_skus (store_id, product_id)
);

CREATE TABLE IF NOT EXISTS cohort_representativeness (
    cohort_id   text NOT NULL REFERENCES cohorts (cohort_id),
    dimension   text NOT NULL,
    level       text NOT NULL,
    population_share real,
    cohort_share     real,
    PRIMARY KEY (cohort_id, dimension, level)
);

CREATE TABLE IF NOT EXISTS experiment_runs (
    experiment_id       text PRIMARY KEY,
    phase               integer NOT NULL,
    stage               text NOT NULL,
    status              text NOT NULL,
    dataset_revision    text NOT NULL,
    dataset_checksum    text NOT NULL,
    cohort_id           text,
    cohort_hash         text,
    seed                integer,
    recovery_model      text,
    recovery_version    text,
    forecast_model      text,
    forecast_version    text,
    masking_version     text,
    simulation_version  text,
    scenario_id         text,
    assumptions_version text,
    config_hash         text NOT NULL,
    code_commit         text NOT NULL,
    clean               boolean NOT NULL,
    execution_env       text,
    run_timestamp       timestamptz NOT NULL,
    results_location    text NOT NULL,
    notes               text
);
CREATE INDEX IF NOT EXISTS ix_experiment_runs_phase ON experiment_runs (phase, run_timestamp);

CREATE TABLE IF NOT EXISTS model_versions (
    model_version_id text PRIMARY KEY,
    kind             text NOT NULL CHECK (kind IN ('recovery', 'forecast')),
    name             text NOT NULL,
    version          text NOT NULL,
    checkpoint_path  text,
    content_hash     text,
    experiment_id    text REFERENCES experiment_runs (experiment_id),
    trained_on       text NOT NULL
);

CREATE TABLE IF NOT EXISTS recovery_runs (
    recovery_run_id text PRIMARY KEY,
    experiment_id   text REFERENCES experiment_runs (experiment_id),
    method          text NOT NULL CHECK (method IN ('seasonal_profile', 'tobit', 'gbm')),
    segment         text NOT NULL CHECK (segment IN ('validation', 'internal_test')),
    level           text NOT NULL CHECK (level IN ('hourly', 'daily')),
    wape real, wpe real, mae real, n integer,
    coverage_90 real, mean_interval_width real,
    rho_ds real, rho_ds_undefined_weight_share real,
    is_selected boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS recovery_results (
    store_id             bigint   NOT NULL,
    product_id           bigint   NOT NULL,
    day                  smallint NOT NULL,
    date                 date     NOT NULL,
    segment              text     NOT NULL,
    observed_sales       real     NOT NULL,
    censored             boolean  NOT NULL,
    stockout_hours       smallint NOT NULL,
    recovered_seasonal   real,
    recovered_tobit      real,
    recovered_gbm        real,
    recovered_lower      real,
    recovered_upper      real,
    relative_uncertainty real,
    PRIMARY KEY (store_id, product_id, day),
    FOREIGN KEY (store_id, product_id) REFERENCES store_skus (store_id, product_id)
);

CREATE TABLE IF NOT EXISTS forecast_runs (
    forecast_run_id text PRIMARY KEY,
    experiment_id   text REFERENCES experiment_runs (experiment_id),
    segment         text NOT NULL CHECK (segment IN ('validation', 'internal_test', 'external')),
    horizon         smallint,             -- NULL = all horizons pooled
    breakdown       text NOT NULL DEFAULT 'overall',
    breakdown_level text NOT NULL DEFAULT 'all',
    pipeline        text NOT NULL CHECK (pipeline IN ('raw', 'recovered')),
    wape real, wpe real, mae real, n_scored integer,
    coverage_q10_q90 real
);

CREATE TABLE IF NOT EXISTS forecast_results (
    store_id          bigint   NOT NULL,
    product_id        bigint   NOT NULL,
    origin_day        smallint NOT NULL,
    horizon           smallint NOT NULL CHECK (horizon BETWEEN 1 AND 7),
    target_day        smallint NOT NULL,
    target_observed   real,
    target_observable boolean,
    raw_q10 real, raw_q25 real, raw_q50 real, raw_q75 real, raw_q90 real,
    recovered_q10 real, recovered_q25 real, recovered_q50 real, recovered_q75 real, recovered_q90 real,
    abs_divergence      real,
    rel_divergence      real,
    material_divergence boolean,
    PRIMARY KEY (store_id, product_id, origin_day, horizon),
    FOREIGN KEY (store_id, product_id) REFERENCES store_skus (store_id, product_id)
);
CREATE INDEX IF NOT EXISTS ix_forecast_results_material ON forecast_results (origin_day, material_divergence);

CREATE TABLE IF NOT EXISTS scenarios (
    scenario_id    text PRIMARY KEY,
    regime         text NOT NULL CHECK (regime IN ('A', 'B')),
    window_name    text NOT NULL,
    intensity      text NOT NULL,
    cost_ratio     real NOT NULL,
    critical_ratio real NOT NULL,
    shelf_life     smallint NOT NULL,
    lead_time      smallint NOT NULL,
    scored_days    text NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_scenarios_lookup ON scenarios (regime, window_name, intensity, cost_ratio, shelf_life, lead_time);

CREATE TABLE IF NOT EXISTS simulation_runs (
    scenario_id text NOT NULL REFERENCES scenarios (scenario_id),
    pipeline    text NOT NULL CHECK (pipeline IN ('raw', 'recovered')),
    ntc real, demand real, sales real, lost real, spoilage real, received real,
    fill_rate real, lost_sales_rate real, spoilage_rate real, inventory_exposure real, orders real,
    PRIMARY KEY (scenario_id, pipeline)
);

CREATE TABLE IF NOT EXISTS scenario_value (
    scenario_id  text PRIMARY KEY REFERENCES scenarios (scenario_id),
    rev          real,
    rev_ci_low   real,
    rev_ci_high  real,
    share_series_rev_positive real,
    share_decisions_material_order_change real,
    delta_lost      real,
    delta_spoilage  real
);

CREATE TABLE IF NOT EXISTS segment_results (
    scenario_id   text NOT NULL REFERENCES scenarios (scenario_id),
    segment_type  text NOT NULL,
    segment       text NOT NULL,
    n_series      integer,
    ntc_raw real, ntc_recovered real, rev real,
    fill_rate_raw real, fill_rate_recovered real, spoilage_rate_raw real, spoilage_rate_recovered real,
    PRIMARY KEY (scenario_id, segment_type, segment)
);

CREATE TABLE IF NOT EXISTS simulation_results (
    scenario_id text   NOT NULL REFERENCES scenarios (scenario_id),
    store_id    bigint NOT NULL,
    product_id  bigint NOT NULL,
    ntc_raw real, ntc_recovered real,
    lost_raw real, lost_recovered real, spoilage_raw real, spoilage_recovered real,
    sales_raw real, sales_recovered real, demand real,
    received_raw real, received_recovered real, exposure_raw real, exposure_recovered real,
    orders_raw real, orders_recovered real,
    PRIMARY KEY (scenario_id, store_id, product_id)
);
CREATE INDEX IF NOT EXISTS ix_simulation_results_series ON simulation_results (store_id, product_id);

CREATE TABLE IF NOT EXISTS decision_recommendations (
    store_id bigint NOT NULL, product_id bigint NOT NULL,
    cost_ratio real NOT NULL, critical_ratio real NOT NULL, shelf_life smallint NOT NULL, lead_time smallint NOT NULL,
    decision_day smallint NOT NULL,
    on_hand_raw real, on_hand_recovered real, outstanding_raw real, outstanding_recovered real,
    forecast_q50_raw real, forecast_q50_recovered real, order_up_to_raw real, order_up_to_recovered real,
    recommended_order_raw real, recommended_order_recovered real,
    sim_lost_raw real, sim_lost_recovered real, sim_spoilage_raw real, sim_spoilage_recovered real,
    sim_fill_rate_raw real, sim_fill_rate_recovered real, sim_ntc_raw real, sim_ntc_recovered real,
    material_order_change boolean,
    PRIMARY KEY (store_id, product_id, cost_ratio, shelf_life, lead_time, decision_day)
);

CREATE TABLE IF NOT EXISTS whatif_inputs (
    store_id bigint NOT NULL, product_id bigint NOT NULL, day smallint NOT NULL,
    demand_eval real NOT NULL, demand_is_observed boolean NOT NULL,
    up_to_raw_r025 real, up_to_raw_r05 real, up_to_raw_r1 real, up_to_raw_r2 real, up_to_raw_r4 real,
    up_to_recovered_r025 real, up_to_recovered_r05 real, up_to_recovered_r1 real, up_to_recovered_r2 real, up_to_recovered_r4 real,
    PRIMARY KEY (store_id, product_id, day)
);

CREATE TABLE IF NOT EXISTS portfolio_indicators (
    store_id bigint NOT NULL, product_id bigint NOT NULL,
    flag_stockout_exposure boolean, flag_recovered_gt_observed boolean, flag_material_divergence boolean,
    flag_order_change boolean, flag_outcome_change boolean, opportunity_flags smallint,
    dri_level text CHECK (dri_level IN ('LOW', 'MEDIUM', 'HIGH')),
    dri_drivers text,
    rel_divergence_h1 real, order_change_rel real, cost_ratio_sensitivity real, default_rev real,
    PRIMARY KEY (store_id, product_id),
    FOREIGN KEY (store_id, product_id) REFERENCES store_skus (store_id, product_id)
);
CREATE INDEX IF NOT EXISTS ix_portfolio_dri ON portfolio_indicators (dri_level, opportunity_flags);

CREATE TABLE IF NOT EXISTS manager_decisions (
    decision_id        serial PRIMARY KEY,
    user_id            integer REFERENCES users (user_id),
    store_id           bigint NOT NULL,
    product_id         bigint NOT NULL,
    decision_day       smallint NOT NULL,
    cost_ratio         real NOT NULL,
    shelf_life         smallint NOT NULL,
    lead_time          smallint NOT NULL,
    pipeline           text NOT NULL CHECK (pipeline IN ('raw', 'recovered')),
    recommended_order  real NOT NULL,
    override_order     real NOT NULL CHECK (override_order >= 0),
    reason             text,
    simulated_lost     real,
    simulated_spoilage real,
    simulated_fill_rate real,
    simulated_ntc      real,
    recommended_ntc    real,
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_manager_decisions_series ON manager_decisions (store_id, product_id, created_at);

CREATE TABLE IF NOT EXISTS decision_history (
    history_id     serial PRIMARY KEY,
    decision_id    integer NOT NULL REFERENCES manager_decisions (decision_id),
    action         text NOT NULL CHECK (action IN ('created', 'updated', 'withdrawn')),
    old_override   real,
    new_override   real,
    actor          text,
    at             timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS app_metadata (
    key   text PRIMARY KEY,
    value text NOT NULL
);

INSERT INTO schema_migrations (version) VALUES ('001_init') ON CONFLICT DO NOTHING;
