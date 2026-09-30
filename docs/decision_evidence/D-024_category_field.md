# D-024: Canonical category field

Generated 2026-09-30 from `artifacts/reports/profiling/` (profiling commit `eaa812c`).

The hierarchy is strictly nested: every product maps to exactly one category at each level, and
every level maps to exactly one parent (max distinct parents = 1 at every step):
`management_group_id` > `first_category_id` > `second_category_id` > `third_category_id` > `product_id`.

| field | levels | min_series_per_level | median_series_per_level | max_series_per_level |
|---|---|---|---|---|
| management_group_id | 7 | 560 | 3679 | 26370 |
| first_category_id | 32 | 2 | 461.5 | 10888 |
| second_category_id | 84 | 1 | 123.5 | 8403 |
| third_category_id | 233 | 1 | 74 | 2012 |

**Choice:** `first_category_id` is the stratification category. It is the first product-category
level below the organisational `management_group_id`, fine enough to distinguish product types
(32 levels) and coarse enough for stable strata. The deeper levels
(84 / 233 levels) are available as model
features. Status: IMPL (flagged).

Weather is recorded per store-day (max 1 distinct value per store-day; up to
268 per city-day), so it is store-level, not city-level.
