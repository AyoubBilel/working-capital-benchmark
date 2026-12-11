# Working-capital benchmark of French listed groups (DSO, DIO, DPO, cash conversion cycle)

How much cash do SEB, Legrand, Stellantis, L'Oréal and six peers tie up in receivables, inventory and payables,
and how does that compare with their margins? This project pulls the figures **straight from the companies'
official annual reports** (ESEF / XBRL filings), computes the working-capital ratios for FY2020–FY2025 and
presents them in a **Power BI dashboard**.

**Finance + supply chain:** DSO is the order-to-cash process, DIO is inventory and planning, and DPO is
procurement and supplier terms. The cash conversion cycle shows how those operational choices appear on the
balance sheet.

![Power BI dashboard](powerbi/screenshots/1_benchmark.jpg)

## Companies and data
| Sector | Companies |
|---|---|
| Consumer goods | SEB, L'Oréal, Danone |
| Building & electrical | Legrand, Schneider Electric, Saint-Gobain |
| Automotive | Stellantis, Renault, Valeo, Michelin |

- **Source:** since 2021, EU-listed companies must publish their annual financial report in **ESEF**, with
  the IFRS statements tagged in XBRL. The filings are downloaded from [filings.xbrl.org](https://filings.xbrl.org)
  as xBRL-JSON (49 annual reports). Each company is identified by its LEI from the GLEIF registry.
- **Coverage:** 57 company-years, FY2020–FY2025. FY2024 is the benchmark year because it is the last year
  with all ten reports filed (Danone's FY2025 report is not on filings.xbrl.org yet).
- **Traceability:** each of the 495 values comes with the XBRL tag and the annual report it was read from,
  in [`data/data_lineage.csv`](data/data_lineage.csv) and on the dashboard's *Data Lineage* page.

## Method
| Metric | Formula | Operational meaning |
|---|---|---|
| **DSO** | trade receivables / revenue × 365 | days to collect from customers |
| **DIO** | inventories / cost of sales × 365 | days of stock on hand |
| **DPO** | trade payables / cost of sales × 365 | days before suppliers are paid |
| **CCC** | DSO + DIO − DPO | days of cash tied up in operations |
| Trade WC % revenue | (receivables + inventories − payables) / revenue | the same thing in money terms |
| Margins | gross, operating (reported IFRS operating income), net | profitability |
| **Cash opportunity** | for each lever, (company days − sector median days) × one day of sales or costs, counted only where the company is worse | cash a move to the sector median would release |

Year-end balances are used. Each fiscal year is read from that year's own annual report, so figures are as
first published. If that report is missing, the comparative column of the next year's report is used.

## Key findings (FY2024)
![Cash conversion cycle](reports/figures/01_ccc_decomposition.png)

1. **Cash cycles range from −37 to +97 days.** The panel median is 10 days. Danone (−37), Renault (−29),
   Valeo (−23), L'Oréal (−13) and Stellantis (−11) are funded by their suppliers: they collect from customers
   before they pay for what they bought. Michelin (97), Legrand (76) and SEB (72) tie up the most cash.
2. **Carmakers show almost no receivables.** DSO is 6 days at Renault and 13 at Stellantis, because dealer and
   customer financing sits in their captive finance arms (shown separately in the reports). Their cash cycle is
   negative even though they hold 45–56 days of inventory.
3. **Schneider Electric collects slowly but pays slowly.** Its DSO of 90 days (distributors and large projects)
   is the highest in the panel, but a DPO of 148 days keeps its cycle at 32 days. Collecting at the sector-median
   pace would release about **€4.7bn**.
4. **Michelin has the largest opportunity (€5.6bn).** It has 107 days of tyre inventory, shorter supplier terms
   (58 days) than its automotive peers, and the longest cycle in the panel.
5. **A high margin does not need a short cycle.** L'Oréal and Legrand both earn about 19% operating margin.
   L'Oréal runs at −13 days, Legrand at +76.
6. **SEB's cycle keeps getting longer.** It rose from 48 days in FY2020 to 77 days in FY2025, mostly because
   suppliers are paid faster (DPO fell from 73 to 54 days).
7. **In total,** moving each lever to its sector median would release about **€18.6bn** across the panel.

| | |
|---|---|
| ![Trend](reports/figures/02_ccc_trend.png) | ![Margin vs CCC](reports/figures/04_margin_vs_ccc.png) |
| ![Heatmap](reports/figures/03_wc_heatmap.png) | ![Cash opportunity](reports/figures/05_cash_opportunity.png) |

## Power BI dashboard
[`powerbi/WC_Benchmark.pbix`](powerbi/WC_Benchmark.pbix) has four pages, with year and sector slicers:
**Benchmark** · **Trends** · **Cash Opportunity** · **Data Lineage**. The whole report is generated from code
in PBIP format (TMDL model + DAX measures + PBIR pages). See [`powerbi/README.md`](powerbi/README.md).

| | |
|---|---|
| ![Trends](powerbi/screenshots/2_trends.jpg) | ![Cash opportunity](powerbi/screenshots/3_cash_opportunity.jpg) |

## Limits to keep in mind
- **Different business models.** Peers in one sector are not identical, so the cash opportunity is indicative,
  not a target.
- **Payables are not all cost of sales.** Trade payables include suppliers of marketing, services and capex,
  while DPO divides by cost of sales only. That inflates DPO for groups with low cost of sales and high
  advertising spend (L'Oréal: 210 days).
- **SEB** presents its income statement by nature (no cost-of-sales line), so its DIO and DPO use total
  operating costs. That understates its days compared with the others.
- **Michelin** reported its trade payables in two lines up to FY2023: with and without reverse factoring.
  Both lines are added together for those years. From FY2024 only the line without reverse factoring is tagged,
  about €0.5bn smaller. Its DPO is therefore a little understated from FY2024 onwards.
- **Year-end balances** miss seasonality within the year.
- **Stellantis FY2020** (PSA before the merger with FCA) is excluded. **2025** includes large write-downs at
  Stellantis and Renault, so their margins drop below zero.

## Run it
```bash
pip install -r requirements.txt
python run_pipeline.py            # downloads any missing filings into data/raw, then rebuilds everything
python run_pipeline.py --offline  # rebuild from the cached filings only
```
The outputs are `data/financials.csv`, `data/working_capital_metrics.csv`, `data/data_lineage.csv`,
`reports/figures/*.png`, `reports/summary.json` and the Power BI tables in `powerbi/data/`. The raw filings
(~320 MB) are not committed: the pipeline downloads them.

```
src/esef.py      company list (LEI, sector) and filing download
src/extract.py   XBRL facts -> one row per company-year, with the tag used for each value
src/metrics.py   DSO / DIO / DPO / CCC, margins, sector benchmarks, cash opportunity
src/figures.py   charts for this README
powerbi/         dashboard (.pbix), PBIP source, generator and screenshots
```

## Skills shown
Financial statement analysis · working-capital management (DSO, DIO, DPO, CCC) · benchmarking · XBRL/ESEF data
extraction · Python (pandas, matplotlib) · Power BI (data model, DAX, report design) · data lineage.

*Data: the companies' ESEF annual financial reports, via filings.xbrl.org. This is a learning project, not
investment advice.*
