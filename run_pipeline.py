"""End-to-end pipeline: annual-report filings -> tidy financials -> ratios -> charts + Power BI tables.

    python run_pipeline.py            # uses the cached filings in data/raw, downloads any missing ones
    python run_pipeline.py --offline  # never touch the network
"""
import json
import sys
from pathlib import Path

import pandas as pd

from src.esef import COMPANIES, download_filings
from src.extract import build_financials
from src.figures import all_figures
from src.metrics import add_benchmarks, add_ratios, ccc_components, sector_table

ROOT = Path(__file__).resolve().parent
RAW, DATA, FIG, PBI = ROOT / "data" / "raw", ROOT / "data", ROOT / "reports" / "figures", ROOT / "powerbi" / "data"
BENCHMARK_YEAR = 2024  # last year with all ten annual reports filed


def main():
    if "--offline" not in sys.argv:
        print("Checking filings on filings.xbrl.org ...")
        download_filings(RAW)

    fin, lineage = build_financials(RAW)
    df = add_benchmarks(add_ratios(fin))
    sectors = sector_table(df)
    parts = ccc_components(df)

    DATA.mkdir(exist_ok=True)
    fin.round(1).to_csv(DATA / "financials.csv", index=False)
    lineage.to_csv(DATA / "data_lineage.csv", index=False)
    df.round(4).to_csv(DATA / "working_capital_metrics.csv", index=False)

    # Power BI tables
    PBI.mkdir(parents=True, exist_ok=True)
    latest = df.groupby("company")["fiscal_year"].transform("max")
    fact = df.assign(is_latest_year=df["fiscal_year"] == latest,
                     year_label="FY" + df["fiscal_year"].astype(str))
    fact.round(4).to_csv(PBI / "fact_company_year.csv", index=False)
    dim = pd.DataFrame([{"company": c, "lei": lei, "sector": s} for c, (lei, s) in COMPANIES.items()])
    dim.to_csv(PBI / "dim_company.csv", index=False)
    years = sorted(df.fiscal_year.unique())
    pd.DataFrame({"fiscal_year": years, "year_label": [f"FY{y}" for y in years]}).to_csv(PBI / "dim_year.csv", index=False)
    sectors.round(4).to_csv(PBI / "sector_benchmark.csv", index=False)
    parts.round(2).to_csv(PBI / "ccc_components.csv", index=False)
    lineage.to_csv(PBI / "data_lineage.csv", index=False)

    all_figures(df, BENCHMARK_YEAR, FIG)

    y = df[df.fiscal_year == BENCHMARK_YEAR].set_index("company")
    summary = {
        "companies": int(df.company.nunique()),
        "company_years": int(len(df)),
        "years": [int(df.fiscal_year.min()), int(df.fiscal_year.max())],
        "xbrl_facts_used": int(len(lineage)),
        "benchmark_year": BENCHMARK_YEAR,
        "ccc_days": y["ccc"].round(1).sort_values().to_dict(),
        "dso_days": y["dso"].round(1).to_dict(),
        "dio_days": y["dio"].round(1).to_dict(),
        "dpo_days": y["dpo"].round(1).to_dict(),
        "operating_margin_pct": (y["operating_margin"] * 100).round(1).to_dict(),
        "cash_opportunity_meur": y["cash_opportunity"].round(0).sort_values(ascending=False).to_dict(),
        "panel_cash_opportunity_meur": round(float(y["cash_opportunity"].sum())),
        "sector_median_ccc": sectors[sectors.fiscal_year == BENCHMARK_YEAR].set_index("sector")["ccc"].round(1).to_dict(),
        "ccc_change_2021_to_benchmark": (df[df.fiscal_year == BENCHMARK_YEAR].set_index("company")["ccc"]
                                         - df[df.fiscal_year == 2021].set_index("company")["ccc"]).round(1).to_dict(),
    }
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
