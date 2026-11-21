# Project Plan

Phased roadmap for the Ecom Profit & Attribution Dashboard. Each checkbox is one request-sized task. Rules and definitions live in [CLAUDE.md](CLAUDE.md).

Legend: **(owner)** = written or decided by the project owner by hand.

## Phase 0: Setup

- [x] Repo scaffold: folders, `.gitignore` (with `data/`), `requirements.txt`
- [x] GCP project + BigQuery datasets `raw`, `staging`, `marts`
- [x] dbt project init: `dbt_project.yml` with var `fx_brl_per_usd: 3.44`, connection profile
- [x] Download Olist data with Kaggle into `data/`

**Done when:** `dbt debug` passes and the Olist CSVs are in `data/`.

## Phase 1: Simulation assumptions

- [x] Write `simulation/config.yaml` with all draft defaults from CLAUDE.md
- [x] **(owner)** Confirm or change every value (delegated to Claude 2026-11-21; choices marked CHOSEN in the file)

**Done when:** `config.yaml` is confirmed and committed.

## Phase 2: Simulation (`simulation/simulate.py`, seed 42)

- [x] product_costs
- [x] fee_rules
- [x] shipping_costs
- [x] order_channel
- [x] returns (depends on reviews and order status)
- [x] ad_spend_daily (depends on order_channel)

**Done when:** re-running the script produces identical CSVs in `data/simulated/`.

## Phase 3: Load to BigQuery

- [x] `simulation/load_to_bq.py`: load Olist + simulated CSVs into `raw`

**Done when:** all tables are in `raw` with the expected row counts.

## Phase 4: Staging models (dbt)

Each model ships with its tests and a `dbt build --select <model>+` run.

- [x] Sources definition
- [x] stg_orders
- [x] stg_order_items
- [x] stg_payments
- [x] stg_ad_spend
- [x] stg_shipping_costs
- [x] stg_returns
- [x] stg_order_channel
- [x] stg_fee_rules

**Done when:** all staging tests pass (`unique` + `not_null` keys, `accepted_values` on status).

## Phase 5: Marts (dbt)

- [x] **(owner)** fct_order_profit (written by Claude at owner's request, 2026-11-21)
- [x] **(owner)** fct_product_profit (written by Claude at owner's request, 2026-11-21)
- [x] **(owner)** fct_channel_daily (written by Claude at owner's request, 2026-11-22)
- [x] **(owner)** fct_daily_summary (written by Claude at owner's request, 2026-11-22)
- [x] Singular test: sum of `fct_daily_summary.revenue` = sum of `fct_order_profit.gross_revenue`
- [ ] Singular test: no order appears in more than one channel
- [x] `accepted_values` test on channel (in `stg_order_channel`, `stg_ad_spend`, `fct_order_profit`)

**Done when:** a full `dbt build` is green.

## Phase 6: Dashboard (Looker Studio, built by hand)

- [ ] **(owner)** Overview page
- [ ] **(owner)** Products page
- [ ] **(owner)** Channels page
- [ ] **(owner)** About page (including the marketplace-as-one-store framing)
- [ ] **(owner)** Footer on every page; chart titles state the finding

**Done when:** each of the 5 questions in the README is answered on a page.

## Phase 7: Write-up

- [ ] Fill in the README Findings section, marking each finding as based on real or simulated inputs
- [ ] Add the dashboard link and screenshots to the README

**Done when:** the README reads as a finished case study.
