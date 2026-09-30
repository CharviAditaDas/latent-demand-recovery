"""Phase 12: compact, validated CSV exports for a supporting Power BI model (artifacts/powerbi/).

Usage:  python scripts/export_powerbi.py

Power BI only consumes these exports; the research pipeline never depends on it. The
waste-vs-availability fact is aggregated by city × category for every L = 1 scenario.
"""

from __future__ import annotations

import polars as pl

from ldr.utils.paths import ARTIFACTS_DIR

APP = ARTIFACTS_DIR / "app"
OUT = ARTIFACTS_DIR / "powerbi"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ss = pl.read_parquet(APP / "store_skus.parquet").join(pl.read_parquet(APP / "stores.parquet"), on="store_id") \
        .join(pl.read_parquet(APP / "skus.parquet"), on="product_id").join(pl.read_parquet(APP / "portfolio_indicators.parquet"), on=["store_id", "product_id"])
    ss.write_csv(OUT / "dim_store_sku.csv")
    scen = pl.read_parquet(APP / "scenarios.parquet")
    scen.write_csv(OUT / "dim_scenario.csv")
    pl.read_parquet(APP / "scenario_value.parquet").write_csv(OUT / "fact_scenario_value.csv")
    pl.read_parquet(APP / "simulation_runs.parquet").write_csv(OUT / "fact_simulation_runs.csv")
    pl.read_parquet(APP / "segment_results.parquet").write_csv(OUT / "fact_segment_results.csv")
    sr = pl.read_parquet(APP / "simulation_results.parquet").join(ss.select("store_id", "product_id", "city_id", "first_category_id"), on=["store_id", "product_id"])
    wa = sr.group_by("scenario_id", "city_id", "first_category_id").agg(
        pl.len().alias("n_series"),
        *[pl.col(c).sum() for c in ("demand", "sales_raw", "sales_recovered", "lost_raw", "lost_recovered", "spoilage_raw", "spoilage_recovered",
                                     "received_raw", "received_recovered", "ntc_raw", "ntc_recovered")],
    ).with_columns(
        (pl.col("sales_raw") / pl.col("demand")).alias("fill_rate_raw"),
        (pl.col("sales_recovered") / pl.col("demand")).alias("fill_rate_recovered"),
        (pl.col("spoilage_raw") / pl.col("received_raw")).alias("spoilage_rate_raw"),
        (pl.col("spoilage_recovered") / pl.col("received_recovered")).alias("spoilage_rate_recovered"),
        ((pl.col("ntc_raw") - pl.col("ntc_recovered")) / pl.col("ntc_raw").abs().clip(lower_bound=1e-6)).alias("rev"),
    ).join(scen, on="scenario_id").sort("scenario_id", "city_id", "first_category_id")
    wa.write_csv(OUT / "fact_waste_availability_city_category.csv")
    pl.read_parquet(APP / "recovery_runs.parquet").write_csv(OUT / "fact_recovery_runs.csv")
    pl.read_parquet(APP / "forecast_runs.parquet").write_csv(OUT / "fact_forecast_runs.csv")
    print({p.name: round(p.stat().st_size / 1e6, 2) for p in sorted(OUT.glob("*.csv"))})


if __name__ == "__main__":
    main()
