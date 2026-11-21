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


if __name__ == "__main__":
    main()
