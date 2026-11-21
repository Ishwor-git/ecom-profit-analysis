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


if __name__ == "__main__":
    main()
