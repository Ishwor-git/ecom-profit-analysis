"""Generate simulated tables. All assumptions come from config.yaml."""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent  # project folder
DATA = ROOT / "data"                           # Olist CSVs from Kaggle
OUT = DATA / "simulated"                       # where simulated CSVs go


def load_config():
    """Read simulation/config.yaml and return it as a dict."""
    config_path = ROOT / "simulation" / "config.yaml"
    with open(config_path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def simulate_product_costs(config, rng):
    """COGS % per product, drawn once per category.

    Grain: one row per product.
    Columns: product_id, product_category_name, cogs_pct
    """
    cfg = config["product_costs"]

    products = pd.read_csv(
        DATA / "olist_products_dataset.csv",
        usecols=["product_id", "product_category_name"],
    )
    # Products with no category get their own "unknown" category.
    products["product_category_name"] = products["product_category_name"].fillna("unknown")

    # Sorted, so each category always gets the same draw for a given seed,
    # whatever order the rows appear in the file.
    categories = sorted(products["product_category_name"].unique())
    draws = rng.uniform(cfg["cogs_pct_min"], cfg["cogs_pct_max"], size=len(categories))
    cogs_by_category = dict(zip(categories, draws))

    products["cogs_pct"] = products["product_category_name"].map(cogs_by_category).round(4)
    return products


def simulate_fee_rules(config):
    """Payment fee rule, copied from config. No randomness.

    Grain: single row.
    Columns: pct_fee, fixed_fee_usd
    Applied in dbt: once per order, on the non-voucher amount paid.
    """
    cfg = config["fee_rules"]
    return pd.DataFrame([{
        "pct_fee": cfg["pct_fee"],
        "fixed_fee_usd": cfg["fixed_fee_usd"],
    }])


def simulate_shipping_costs(config, rng):
    """What shipping really cost the store, per order.

    Input grain:  order item (olist_order_items_dataset)
    Output grain: one row per order that has items (any status)
    Columns: order_id, freight_charged_brl, cost_factor, shipping_cost_brl

    Money stays in BRL: conversion to USD happens once, in dbt staging.
    Orders with free freight (0) get shipping cost 0, per the formula.
    """
    cfg = config["shipping_costs"]

    items = pd.read_csv(
        DATA / "olist_order_items_dataset.csv",
        usecols=["order_id", "freight_value"],
    )
    # Sum to order level first: one parcel, one shipping cost per order.
    # groupby sorts by order_id, so draws line up the same way every run.
    orders = (
        items.groupby("order_id", as_index=False)["freight_value"].sum()
        .rename(columns={"freight_value": "freight_charged_brl"})
    )

    orders["cost_factor"] = rng.uniform(
        cfg["cost_factor_min"], cfg["cost_factor_max"], size=len(orders)
    ).round(4)
    orders["shipping_cost_brl"] = (orders["freight_charged_brl"] * orders["cost_factor"]).round(2)
    return orders


def simulate_order_channel(config, rng):
    """First-touch marketing channel for every order.

    Grain: one row per order (all statuses).
    Columns: order_id, channel
    Each order gets exactly one channel, drawn with the config's mix weights.
    """
    mix = config["order_channel"]["mix"]
    channels = list(mix.keys())
    weights = list(mix.values())

    orders = (
        pd.read_csv(DATA / "olist_orders_dataset.csv", usecols=["order_id"])
        .sort_values("order_id", ignore_index=True)  # stable order for draws
    )
    orders["channel"] = rng.choice(channels, size=len(orders), p=weights)
    return orders


def simulate_returns(config, rng):
    """Which delivered orders were refunded.

    Input grains:
      orders   - one row per order (status)
      items    - one row per order item (price, product)
      products - one row per product (category)
      reviews  - one row per review; some orders have several
    Output grain: one row per delivered order.
    Columns: order_id, main_category, review_score, refund_probability,
             is_refunded, refund_share

    Refund amount is NOT computed here: dbt applies refund_share to the
    order's revenue, so all money logic stays in one place.
    """
    cfg = config["returns"]

    # 1. Eligible orders only (delivered), sorted for stable draws.
    orders = pd.read_csv(
        DATA / "olist_orders_dataset.csv", usecols=["order_id", "order_status"]
    )
    orders = (
        orders[orders["order_status"].isin(cfg["eligible_statuses"])]
        [["order_id"]].sort_values("order_id", ignore_index=True)
    )

    # 2. Main category per order = category of its highest-priced item
    #    (ties: lowest order_item_id). Same "unknown" rule as product_costs.
    items = pd.read_csv(
        DATA / "olist_order_items_dataset.csv",
        usecols=["order_id", "order_item_id", "product_id", "price"],
    )
    products = pd.read_csv(
        DATA / "olist_products_dataset.csv",
        usecols=["product_id", "product_category_name"],
    )
    products["product_category_name"] = products["product_category_name"].fillna("unknown")
    main_item = (
        items.sort_values(["order_id", "price", "order_item_id"], ascending=[True, False, True])
        .drop_duplicates("order_id")  # keeps the first row per order = main item
        .merge(products, on="product_id", how="left")
    )
    orders = orders.merge(
        main_item[["order_id", "product_category_name"]], on="order_id", how="left"
    ).rename(columns={"product_category_name": "main_category"})

    # 3. Latest review per order (latest creation date, then latest answer).
    reviews = pd.read_csv(
        DATA / "olist_order_reviews_dataset.csv",
        usecols=["order_id", "review_score", "review_creation_date", "review_answer_timestamp"],
    )
    latest_review = (
        reviews.sort_values(["order_id", "review_creation_date", "review_answer_timestamp"])
        .drop_duplicates("order_id", keep="last")
    )
    orders = orders.merge(
        latest_review[["order_id", "review_score"]], on="order_id", how="left"
    )
    orders["review_score"] = orders["review_score"].astype("Int64")  # whole numbers, blank if none

    # 4. One base refund rate per category (sorted for stable draws).
    categories = sorted(orders["main_category"].unique())
    base_rates = rng.uniform(cfg["base_rate_min"], cfg["base_rate_max"], size=len(categories))
    base_p = orders["main_category"].map(dict(zip(categories, base_rates)))

    # 5. Bad review -> multiply the ODDS, then convert back to a probability.
    is_bad = (orders["review_score"] <= cfg["low_review_max_score"]).fillna(False)
    odds = base_p / (1 - base_p)
    odds = odds.where(~is_bad, odds * cfg["low_review_odds_multiplier"])
    orders["refund_probability"] = (odds / (1 + odds)).round(4)

    # 6. Draw: refunded if a uniform 0-1 number falls below the probability.
    orders["is_refunded"] = rng.random(len(orders)) < orders["refund_probability"]
    orders["refund_share"] = orders["is_refunded"] * cfg["refund_share"]
    return orders


def simulate_ad_spend_daily(config, rng, order_channel):
    """Daily ad spend and platform-reported results per paid channel.

    Input grains:
      order_channel - one row per order (simulated above)
      orders        - one row per order (status, purchase time)
      items         - one row per order item (price, freight)
    Output grain: one row per paid channel × calendar day (full date range,
      zero rows filled in for days without orders).
    Columns: date, channel, true_orders, spend_usd, platform_conversions,
             platform_revenue_brl

    Currencies: spend is USD (from config); platform revenue is BRL (from
    Olist order values) and is converted once, in dbt staging.
    """
    cfg = config["ad_spend_daily"]
    channels = cfg["paid_channels"]

    # 1. Value of each order = sum of the chosen item columns (order level).
    items = pd.read_csv(
        DATA / "olist_order_items_dataset.csv",
        usecols=["order_id", *cfg["order_value_columns"]],
    )
    items["order_value_brl"] = items[cfg["order_value_columns"]].sum(axis=1)
    order_value = items.groupby("order_id", as_index=False)["order_value_brl"].sum()

    # 2. Counted orders on paid channels, with their purchase date.
    orders = pd.read_csv(
        DATA / "olist_orders_dataset.csv",
        usecols=["order_id", "order_status", "order_purchase_timestamp"],
        parse_dates=["order_purchase_timestamp"],
    )
    orders["date"] = orders["order_purchase_timestamp"].dt.normalize()
    counted = (
        orders[~orders["order_status"].isin(cfg["excluded_statuses"])]
        .merge(order_channel, on="order_id")
        .merge(order_value, on="order_id", how="left")
    )
    counted = counted[counted["channel"].isin(channels)]

    # 3. True daily results per channel.
    daily = counted.groupby(["channel", "date"]).agg(
        true_orders=("order_id", "count"),
        true_revenue_brl=("order_value_brl", "sum"),
    )

    # 4. Full grid: every paid channel × every day in the range, zeros filled.
    all_days = pd.date_range(orders["date"].min(), orders["date"].max(), freq="D")
    grid = pd.MultiIndex.from_product([channels, all_days], names=["channel", "date"])
    daily = daily.reindex(grid, fill_value=0).reset_index()  # sorted: channel, date

    # 5. Spend = true orders × cost per order × log-normal noise (median 1).
    cost = daily["channel"].map(cfg["cost_per_attributed_order_usd"])
    noise = rng.lognormal(mean=0.0, sigma=cfg["daily_noise_sd"], size=len(daily))
    daily["spend_usd"] = (daily["true_orders"] * cost * noise).round(2)

    # 6. Platforms over-count conversions; revenue = their conversions × true AOV.
    factor = daily["channel"].map(cfg["platform_overcount_factor"])
    daily["platform_conversions"] = (daily["true_orders"] * factor).round(2)
    true_aov = (daily["true_revenue_brl"] / daily["true_orders"]).fillna(0)  # 0/0 -> 0
    daily["platform_revenue_brl"] = (daily["platform_conversions"] * true_aov).round(2)

    daily["date"] = daily["date"].dt.date
    return daily[["date", "channel", "true_orders", "spend_usd",
                  "platform_conversions", "platform_revenue_brl"]]


def main():
    config = load_config()
    rng = np.random.default_rng(config["seed"])
    OUT.mkdir(parents=True, exist_ok=True)

    product_costs = simulate_product_costs(config, rng)
    product_costs.to_csv(OUT / "product_costs.csv", index=False)
    print(
        f"product_costs: {len(product_costs):,} products, "
        f"{product_costs['product_category_name'].nunique()} categories"
    )

    fee_rules = simulate_fee_rules(config)
    fee_rules.to_csv(OUT / "fee_rules.csv", index=False)
    print(f"fee_rules: {len(fee_rules)} row")

    shipping_costs = simulate_shipping_costs(config, rng)
    shipping_costs.to_csv(OUT / "shipping_costs.csv", index=False)
    print(f"shipping_costs: {len(shipping_costs):,} orders")

    order_channel = simulate_order_channel(config, rng)
    order_channel.to_csv(OUT / "order_channel.csv", index=False)
    print(f"order_channel: {len(order_channel):,} orders")

    returns = simulate_returns(config, rng)
    returns.to_csv(OUT / "returns.csv", index=False)
    print(f"returns: {len(returns):,} delivered orders, {returns['is_refunded'].sum():,} refunded")

    ad_spend_daily = simulate_ad_spend_daily(config, rng, order_channel)
    ad_spend_daily.to_csv(OUT / "ad_spend_daily.csv", index=False)
    print(f"ad_spend_daily: {len(ad_spend_daily):,} channel-days")


if __name__ == "__main__":
    main()
