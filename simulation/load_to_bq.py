"""Load Olist + simulated CSVs into BigQuery `raw` using load jobs.

- Load jobs only (BigQuery sandbox allows no streaming inserts or DML).
- Explicit schema per table: no type guessing.
- WRITE_TRUNCATE: re-running replaces each table instead of appending.
- Auth: Application Default Credentials (gcloud auth application-default login).

Table name = CSV file name without ".csv". Columns keep their source names;
cleaning and renaming happen in dbt staging.
"""
from pathlib import Path

from google.cloud import bigquery

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SIM = DATA / "simulated"

PROJECT = "ecom-profit-analysis-1331"
DATASET = "raw"
LOCATION = "US"

S, I, F, B, D, TS = "STRING", "INT64", "FLOAT64", "BOOL", "DATE", "TIMESTAMP"

# file path -> list of (column, type), in the CSV's column order.
TABLES = {
    # --- Olist (real) ------------------------------------------------------
    DATA / "olist_orders_dataset.csv": [
        ("order_id", S), ("customer_id", S), ("order_status", S),
        ("order_purchase_timestamp", TS), ("order_approved_at", TS),
        ("order_delivered_carrier_date", TS), ("order_delivered_customer_date", TS),
        ("order_estimated_delivery_date", TS),
    ],
    DATA / "olist_customers_dataset.csv": [
        ("customer_id", S), ("customer_unique_id", S),
        ("customer_zip_code_prefix", S),  # STRING keeps leading zeros
        ("customer_city", S), ("customer_state", S),
    ],
    DATA / "olist_order_items_dataset.csv": [
        ("order_id", S), ("order_item_id", I), ("product_id", S), ("seller_id", S),
        ("shipping_limit_date", TS), ("price", F), ("freight_value", F),
    ],
    DATA / "olist_order_payments_dataset.csv": [
        ("order_id", S), ("payment_sequential", I), ("payment_type", S),
        ("payment_installments", I), ("payment_value", F),
    ],
    DATA / "olist_order_reviews_dataset.csv": [
        ("review_id", S), ("order_id", S), ("review_score", I),
        ("review_comment_title", S), ("review_comment_message", S),
        ("review_creation_date", TS), ("review_answer_timestamp", TS),
    ],
    DATA / "olist_products_dataset.csv": [
        ("product_id", S), ("product_category_name", S),
        ("product_name_lenght", I), ("product_description_lenght", I),  # sic
        ("product_photos_qty", I), ("product_weight_g", I),
        ("product_length_cm", I), ("product_height_cm", I), ("product_width_cm", I),
    ],
    DATA / "product_category_name_translation.csv": [
        ("product_category_name", S), ("product_category_name_english", S),
    ],
    # --- Simulated (simulation/simulate.py) --------------------------------
    SIM / "product_costs.csv": [
        ("product_id", S), ("product_category_name", S), ("cogs_pct", F),
    ],
    SIM / "fee_rules.csv": [
        ("pct_fee", F), ("fixed_fee_usd", F),
    ],
    SIM / "shipping_costs.csv": [
        ("order_id", S), ("freight_charged_brl", F), ("cost_factor", F),
        ("shipping_cost_brl", F),
    ],
    SIM / "order_channel.csv": [
        ("order_id", S), ("channel", S),
    ],
    SIM / "returns.csv": [
        ("order_id", S), ("main_category", S), ("review_score", I),
        ("refund_probability", F), ("is_refunded", B), ("refund_share", F),
    ],
    SIM / "ad_spend_daily.csv": [
        ("date", D), ("channel", S), ("true_orders", I), ("spend_usd", F),
        ("platform_conversions", F), ("platform_revenue_brl", F),
    ],
}


def load_csv(client, path, columns):
    """Load one CSV into raw.<file stem>, replacing the table. Returns row count."""
    table_id = f"{PROJECT}.{DATASET}.{path.stem}"
    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.CSV,
        schema=[bigquery.SchemaField(name, kind) for name, kind in columns],
        skip_leading_rows=1,               # header row (also skips the BOM)
        allow_quoted_newlines=True,        # review texts contain line breaks
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    with open(path, "rb") as f:
        job = client.load_table_from_file(f, table_id, job_config=job_config)
    job.result()  # wait; raises if the load failed
    return client.get_table(table_id).num_rows


def main():
    missing = [p for p in TABLES if not p.exists()]
    if missing:
        raise SystemExit(
            "Missing CSVs (run the Kaggle download and simulate.py first):\n  "
            + "\n  ".join(str(p.relative_to(ROOT)) for p in missing)
        )

    client = bigquery.Client(project=PROJECT, location=LOCATION)
    for path, columns in TABLES.items():
        rows = load_csv(client, path, columns)
        print(f"{DATASET}.{path.stem:40s} {rows:>9,} rows")


if __name__ == "__main__":
    main()
