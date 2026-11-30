# Ecom Profit & Attribution Dashboard

A Looker Studio dashboard on BigQuery that shows the **true profit per order, product and channel** for an online store, after all costs. Revenue alone hides what actually makes money, so this project carries every order through discounts, product costs, shipping, payment fees, refunds and ad spend.

It is built on the real [Olist Brazilian E-commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) plus a simulated cost and ad-spend layer.

> **Status:** work in progress. The pipeline and dashboard are not built yet.

## Questions the dashboard answers

1. Am I making money each month after ads and all costs?
2. Which products make profit, not just revenue?
3. Which ad channel really pays back vs. what the platform claims?
4. How much can I afford to pay to acquire a customer?
5. Where is margin leaking: discounts, shipping, returns or fees?

## Data

### Real: Olist orders

- Kaggle `olistbr/brazilian-ecommerce`, about 100k orders from 2016 to 2018.
- Includes orders, order items, payments, reviews, products, category translations and customers.
- **Framing:** Olist is a marketplace, but this project treats it as one store.

### Simulated: costs, channels and ad spend

Olist does not publish costs or marketing data, so `simulation/simulate.py` generates them. The simulation is reproducible: it uses a fixed seed (`42`), and every assumption lives in `simulation/config.yaml`. The values below are **draft defaults** and may change.

| Table | Grain | Logic |
| --- | --- | --- |
| product_costs | product | COGS as a % of price, set per category, between 35% and 65%. |
| fee_rules | single row | Payment fee of 2.9% + $0.30 per order on non-voucher payments. |
| shipping_costs | order | Actual shipping cost = freight charged × a random factor of 1.0–1.4 (the store sometimes subsidises shipping). |
| returns | order | Base refund rate of 3–8% by category, with ×3 odds when the review score is ≤ 2. Only delivered orders can be refunded, and refunds are full. |
| order_channel | order | First-touch channel. Mix: Meta 30%, Google 25%, TikTok 10%, Email 15%, Organic 20%. |
| ad_spend_daily | channel × day | Meta, Google and TikTok only. Spend follows each channel's daily attributed orders, with noise. Platform-reported conversions over-count true attributed orders by a per-channel factor (draft: Meta 1.5×, Google 1.2×, TikTok 1.5×). |

Parameters are not tuned to produce any particular result.

## Key assumptions

- **Currency:** all money is in USD. BRL is converted once, in staging, at a fixed rate of **1 USD = 3.44 BRL**. That rate is the average of the 2016–2018 annual averages per FRED (3.49, 3.19, 3.65), and it is defined once as the dbt var `fx_brl_per_usd`.
- **Attribution:** first-touch, from the simulated `order_channel` table.
- **Customers:** identified by `customer_unique_id`, because Olist's `customer_id` changes with every order.
- **Discounts:** payments with `payment_type = 'voucher'` count as discounts.
- **Order status:** canceled and unavailable orders are excluded from revenue in the marts but kept in staging.
- **Reviews:** when an order has several reviews, only the latest one is used.
- **Categories:** Portuguese category names are translated to English. Products with no category are labelled `unknown`.

## Metric definitions

| Metric | Definition |
| --- | --- |
| Contribution margin | revenue − discounts − COGS − shipping cost − payment fees − refunds |
| Profit after ads | contribution margin − ad spend |
| MER | total revenue ÷ total ad spend |
| Platform ROAS | platform-reported revenue ÷ channel spend |
| True ROAS | attributed order revenue ÷ channel spend |
| Profit ROAS | attributed contribution margin ÷ channel spend (below 1.0 means the channel loses money) |
| CAC | channel spend ÷ new customers from that channel |
| Break-even ROAS | 1 ÷ contribution margin % |
| Return rate | refunded orders ÷ delivered orders |
| Shipping subsidy | shipping cost − freight charged to the customer |

## Architecture

```
Kaggle CSVs ─┐
             ├─► BigQuery `raw` ─► dbt `staging` ─► dbt `marts` ─► Looker Studio
simulate.py ─┘
```

- **Stack:** Python 3 (pandas, numpy), BigQuery, dbt Core with dbt-bigquery, and Looker Studio.
- **staging** (`stg_*`): cleaned, typed, converted to USD, one row per entity.
- **marts** (`fct_*`): order, product × month, channel × day and daily summary tables. Looker Studio reads only from `marts`.

| Model | Grain |
| --- | --- |
| fct_order_profit | order |
| fct_product_profit | product × month |
| fct_channel_daily | channel × day |
| fct_daily_summary | day |

### Repo layout

```
.
├── CLAUDE.md
├── README.md
├── data/                    # raw downloads, gitignored
├── simulation/
│   ├── config.yaml          # every simulation assumption lives here
│   ├── simulate.py          # writes simulated tables to data/simulated/
│   └── load_to_bq.py        # loads Olist + simulated CSVs into BigQuery `raw`
└── dbt/
    ├── dbt_project.yml
    └── models/
        ├── staging/
        └── marts/
```

## How to run

Prerequisites: Python 3, a Google Cloud project with BigQuery, dbt Core with dbt-bigquery, and Kaggle API credentials.

```bash
kaggle datasets download -d olistbr/brazilian-ecommerce -p data/ --unzip
python simulation/simulate.py
python simulation/load_to_bq.py
cd dbt && dbt build
```

## Findings

Period: **Jan 2017 – Aug 2018**, the 20 complete months. Sep–Dec 2016 and Sep 2018 have too few orders to count as full months.

Each finding is tagged by what it rests on:

- **[Real]** comes from Olist data only.
- **[Simulated]** depends on the simulated cost, return, channel or ad-spend layer. It shows what the dashboard can detect, not Olist's true economics.

### 1. Am I making money each month after ads and all costs?

- **[Simulated]** Yes, in all 20 months. Profit after ads totals **$552.5K** on **$4.56M** gross sales and **$682.3K** ad spend. The weakest month is Jan 2017 at $5.6K; the strongest is May 2018 at $47.4K.
- **[Real]** Orders grew from **787** in Jan 2017 to a peak of **7,421** in Nov 2017, then held at roughly 6–7K a month through 2018.
- **[Real]** Repeat buying is rare: **94,693 of 97,905** orders (97%) were a customer's first order with a sale.

### 2. Which products make profit, not just revenue?

- **[Simulated]** The biggest seller is not the most profitable. health_beauty has the most revenue (**$364K**) but ranks **3rd in profit**, keeping only **24.3%** of its sales. watches_gifts ($347K revenue, 35.2% margin) earns the most profit at **$122K**.
- **[Simulated]** Three of the five biggest categories (health_beauty, bed_bath_table, computers_accessories) keep only **22–24%** of each sale. Others such as auto (44.3%) and sports_leisure (41.7%) keep almost twice as much.
- **[Simulated]** No category loses money over the period. The margin gap comes mostly from product cost (COGS). COGS is a random 35–65% per category in the simulation, so these rankings show the method, not real Olist margins.

### 3. Which ad channel really pays back vs. what the platform claims?

| Channel | Spend | Platform ROAS | True ROAS | Profit ROAS |
| --- | --- | --- | --- | --- |
| Meta | $331K | 6.19 | 4.13 | 1.11 |
| Google | $221K | 6.15 | 5.12 | 1.41 |
| TikTok | $130K | 5.26 | 3.51 | **0.95** |

- **[Simulated]** Meta and Google report almost the same ROAS (6.2), but Google really returns about **25% more** revenue per dollar (5.12 vs. 4.13).
- **[Simulated]** TikTok reports 5.3× but returns **$0.95 of margin per $1** spent, so it loses money. It is below break-even in **13 of 20 months**. Google is above break-even in all 20, and Meta hovers just above it.
- **Caveat:** the platform over-count factors (1.5× / 1.2× / 1.5×) and the cost per order ($11 / $9 / $13) are assumptions in `config.yaml`. TikTok's assumed $13 per order is close to the average order's ~$13 margin, so its break-even result follows largely from that choice. The finding shows how the dashboard exposes an unprofitable channel. It is not evidence about TikTok itself.

### 4. How much can I afford to pay to acquire a customer?

- **[Simulated]** About **$13**, the contribution margin of an average new customer. It is almost the same for every channel ($12.89–$13.15) and nearly equal to first-order margin, because few customers buy again.
- **[Simulated]** CAC is **$9.35** for Google, **$11.61** for Meta and **$13.65** for TikTok, the only channel above the limit.

### 5. Where is margin leaking?

Of every $1 of gross sales (product price + freight):

| Cost | Share | Based on |
| --- | --- | --- |
| COGS | 44.9% | Simulated |
| Shipping cost | 17.1% | Simulated (on real freight) |
| Refunds | 5.3% | Simulated (driven partly by real review scores) |
| Payment fees | 3.5% | Simulated rule on real payments |
| Discounts (vouchers) | 2.2% | **Real** |
| **Contribution margin** | **27.1%** | |

- **[Simulated]** Most shipping cost is passed on to customers as freight. The real leak is the **shipping subsidy**, shipping cost above freight charged, which is **$129.8K (2.8% of sales)**.
- **[Simulated]** After product cost, **refunds are the largest leak (5.3%)**, ahead of fees, the shipping subsidy and discounts. They are concentrated in a few categories: office_furniture refunds **10.8%** of delivered items and computers_accessories **9.2%**, against 4.0% for sports_leisure. Return rates follow real review scores (bad reviews triple the odds of a refund), so the ranking partly reflects real customer dissatisfaction.
- **[Real]** Discounts are small: vouchers make up **2.2%** of sales.

## Limitations

- Costs, returns, channels and ad spend are **simulated**. Findings about profit, channels and CAC illustrate the method, not Olist's real economics.
- Olist is a marketplace, but this project treats it as a single store.
- A single fixed exchange rate is used for the whole period, so currency movements over time are ignored.
