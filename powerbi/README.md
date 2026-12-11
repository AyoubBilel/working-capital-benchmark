# Power BI dashboard

**[`WC_Benchmark.pbix`](WC_Benchmark.pbix)** is the finished 4-page dashboard, with the data already loaded.
Open it in Power BI Desktop.

The report is also kept **as code**. [`build_pbip.py`](build_pbip.py) generates the TMDL semantic model, the
DAX measures and the PBIR report pages. The generated Power BI Project (PBIP) is in [`pbip/`](pbip/).

## Pages
| Page | What it shows |
|---|---|
| **1. Benchmark** | Year and sector slicers; KPI cards (companies, revenue covered, median cash cycle, median operating margin, cash to release); stacked **DSO + DIO − DPO** bars by company; **operating margin vs cash cycle** bubble chart; ratio table |
| **2. Trends** | Company and sector slicers; cash conversion cycle, operating margin and trade WC % revenue for FY2020–FY2025; DSO / DIO / DPO by year |
| **3. Cash Opportunity** | Cash released if each lever reached the sector median, split by lever; what one day of DSO / DIO / DPO is worth in EUR m |
| **4. Data Lineage** | Every extracted value with its XBRL tag and the annual report it comes from |

![Benchmark](screenshots/1_benchmark.jpg)
![Trends](screenshots/2_trends.jpg)
![Cash opportunity](screenshots/3_cash_opportunity.jpg)
![Data lineage](screenshots/4_data_lineage.jpg)

## Data model
A star schema loaded from the CSV files in [`data/`](data/), which `python run_pipeline.py` writes. The files
are read through one Power Query parameter, **`DataFolder`**.

| Table | Grain |
|---|---|
| `fact_company_year` | 1 row per company and fiscal year: balances, P&L, ratios, sector medians, cash opportunity |
| `ccc_components` | 1 row per company × year × component (DSO, DIO, −DPO), for the stacked bars |
| `sector_benchmark` | 1 row per sector and year (medians) |
| `data_lineage` | 1 row per extracted value (XBRL tag, source report, URL) |
| `dim_company`, `dim_year` | dimensions that filter the tables above |

Year-level measures (`DSO (days)`, `CCC (days)`, `Operating Margin`, `Cash Opportunity (EUR m)` and others)
show the year picked in the slicer. With no year picked they show **FY2024**, the last year with all ten reports.
`... Trend` measures follow the year axis instead. All measures are defined in [`build_pbip.py`](build_pbip.py).

## Refresh with new data
1. Run `python run_pipeline.py` from the repo root.
2. In Power BI Desktop: **Transform data → Edit parameters**. Set `DataFolder` to the full path of this repo's
   `powerbi\data\` folder, ending with `\`, then click **Refresh**.

## Rebuild the report from code
```bash
python powerbi/build_pbip.py powerbi/pbip
```
Then open `powerbi/pbip/WC_Benchmark.pbip` in Power BI Desktop and click **Refresh**.

> **Windows tip:** keep the repo in a short path such as `C:\Users\<you>\Documents\working-capital-benchmark`.
> PBIP projects have deep folder trees and can exceed Windows' 260-character path limit.
