-- 003_final_phase: additive schema for the final phase (exact decision quantiles, normalized NTC,
-- paired bootstrap, daily ordering). Nothing is dropped, renamed or rewritten: existing tables only
-- gain nullable columns, and three new compact serving tables are created. User tables are untouched.
-- Units are normalized; economic values are relative and counterfactual (never currency).

-- Pooled outcome per scenario and policy. `ntc` stays the un-normalized mismatch cost
-- (Cu*lost + Co*spoilage); `ntc_normalized` is the Normalized Total Cost = ntc / demand (D-034).
ALTER TABLE simulation_runs ADD COLUMN IF NOT EXISTS n_series            integer;
ALTER TABLE simulation_runs ADD COLUMN IF NOT EXISTS ntc_normalized      real;
ALTER TABLE simulation_runs ADD COLUMN IF NOT EXISTS spoilage_per_demand real;
ALTER TABLE simulation_runs ADD COLUMN IF NOT EXISTS mean_daily_order    real;

-- Paired raw-vs-recovered comparison per scenario. delta_ntc_pct = 100 * rev (identical demand).
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS n_series                     integer;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS delta_ntc_pct                real;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS delta_ntc_pct_ci_low         real;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS delta_ntc_pct_ci_high        real;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS verdict                      text;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS n_boot                       integer;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS mean_abs_order_diff          real;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS rel_total_order_diff         real;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS share_orders_higher_recovered real;
ALTER TABLE scenario_value ADD COLUMN IF NOT EXISTS share_orders_lower_recovered  real;

-- Pinball loss and empirical coverage of every decision quantile (forecast-1.1). horizon 0 = all horizons pooled.
CREATE TABLE IF NOT EXISTS quantile_eval (
    target          text     NOT NULL,
    segment         text     NOT NULL CHECK (segment IN ('validation', 'internal_test', 'external')),
    pipeline        text     NOT NULL CHECK (pipeline IN ('raw', 'recovered')),
    horizon         smallint NOT NULL CHECK (horizon BETWEEN 0 AND 7),
    quantile_label  text     NOT NULL,
    quantile_name   text     NOT NULL,
    quantile        double precision NOT NULL,
    model_version   text     NOT NULL,
    fit             text,
    n_scored        integer,
    pinball_loss    real,
    coverage        real,
    coverage_strict real,
    coverage_gap    real,
    mean_forecast   real,
    mean_observed   real,
    pinball_loss_unadjusted real,
    experiment_id   text REFERENCES experiment_runs (experiment_id),
    PRIMARY KEY (target, segment, pipeline, horizon, quantile_label)
);

-- Decision quantiles for all seven horizons at the display origins (same keys as forecast_results).
-- q50 is the frozen forecast-1.0 median; q20/q33/q67/q80 are the forecast-1.1 models.
CREATE TABLE IF NOT EXISTS forecast_quantile_extension (
    store_id   bigint   NOT NULL,
    product_id bigint   NOT NULL,
    origin_day smallint NOT NULL,
    horizon    smallint NOT NULL CHECK (horizon BETWEEN 1 AND 7),
    target_day smallint NOT NULL,
    raw_q20 real, raw_q33 real, raw_q50 real, raw_q67 real, raw_q80 real,
    recovered_q20 real, recovered_q33 real, recovered_q50 real, recovered_q67 real, recovered_q80 real,
    PRIMARY KEY (store_id, product_id, origin_day, horizon),
    FOREIGN KEY (store_id, product_id) REFERENCES store_skus (store_id, product_id)
);

-- Portfolio totals per simulated day, scenario and policy (all series pooled).
CREATE TABLE IF NOT EXISTS simulation_daily (
    scenario_id text     NOT NULL REFERENCES scenarios (scenario_id),
    pipeline    text     NOT NULL CHECK (pipeline IN ('raw', 'recovered')),
    day         smallint NOT NULL,
    scored      boolean  NOT NULL,
    demand real, order_up_to real, inventory_position real, orders real, received real,
    sales real, lost real, spoilage real, end_on_hand real,
    PRIMARY KEY (scenario_id, pipeline, day)
);

INSERT INTO schema_migrations (version) VALUES ('003_final_phase') ON CONFLICT DO NOTHING;
