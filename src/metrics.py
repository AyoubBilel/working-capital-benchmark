"""Working-capital and margin ratios, peer benchmarks and the cash that better working capital would release.

Definitions (year-end balances, 365-day year):
    DSO = trade receivables / revenue x 365            days of sales not yet collected
    DIO = inventories / cost of sales x 365             days of stock on hand
    DPO = trade payables / cost of sales x 365          days suppliers are paid after
    CCC = DSO + DIO - DPO                               days of cash tied up in operations
"""
import numpy as np
import pandas as pd

DAYS = 365


def add_ratios(fin: pd.DataFrame) -> pd.DataFrame:
    df = fin.copy()
    df["dso"] = df["trade_receivables"] / df["revenue"] * DAYS
    df["dio"] = df["inventories"] / df["cost_base"] * DAYS
    df["dpo"] = df["trade_payables"] / df["cost_base"] * DAYS
    df["ccc"] = df["dso"] + df["dio"] - df["dpo"]
    df["trade_working_capital"] = df["trade_receivables"] + df["inventories"] - df["trade_payables"]
    df["twc_pct_revenue"] = df["trade_working_capital"] / df["revenue"]
    df["gross_margin"] = df["gross_profit"] / df["revenue"]
    df["operating_margin"] = df["operating_income"] / df["revenue"]
    df["net_margin"] = df["net_income"] / df["revenue"]
    df["ocf_margin"] = df["operating_cash_flow"] / df["revenue"]
    df["cash_conversion"] = np.where(df["net_income"] > 0, df["operating_cash_flow"] / df["net_income"], np.nan)
    df = df.sort_values(["company", "fiscal_year"])
    df["revenue_growth"] = df.groupby("company")["revenue"].pct_change()
    df["ccc_change"] = df.groupby("company")["ccc"].diff()
    # value of one day: what one day less of DSO (or DIO / more DPO) frees up
    df["one_day_sales"] = df["revenue"] / DAYS
    df["one_day_costs"] = df["cost_base"] / DAYS
    return df.reset_index(drop=True)


def add_benchmarks(df: pd.DataFrame) -> pd.DataFrame:
    """Compare each company with its sector and with the whole panel in the same year."""
    df = df.copy()
    for m in ("dso", "dio", "dpo", "ccc", "operating_margin"):
        df[f"{m}_sector_median"] = df.groupby(["sector", "fiscal_year"])[m].transform("median")
        df[f"{m}_panel_median"] = df.groupby("fiscal_year")[m].transform("median")
    df["ccc_sector_best"] = df.groupby(["sector", "fiscal_year"])["ccc"].transform("min")
    df["ccc_rank_in_year"] = df.groupby("fiscal_year")["ccc"].rank(method="min").astype("Int64")
    # Cash released if each lever moved to the sector median (only where the company is worse).
    df["cash_opportunity_dso"] = (df["dso"] - df["dso_sector_median"]).clip(lower=0) * df["one_day_sales"]
    df["cash_opportunity_dio"] = (df["dio"] - df["dio_sector_median"]).clip(lower=0) * df["one_day_costs"]
    df["cash_opportunity_dpo"] = (df["dpo_sector_median"] - df["dpo"]).clip(lower=0) * df["one_day_costs"]
    df["cash_opportunity"] = df[["cash_opportunity_dso", "cash_opportunity_dio", "cash_opportunity_dpo"]].sum(axis=1)
    return df


def sector_table(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["sector", "fiscal_year"])
    out = g[["dso", "dio", "dpo", "ccc", "gross_margin", "operating_margin", "twc_pct_revenue"]].median()
    out["companies"] = g.size()
    return out.reset_index()


def ccc_components(df: pd.DataFrame) -> pd.DataFrame:
    """Long table for the stacked DSO + DIO - DPO chart (DPO negative)."""
    parts = []
    for comp, col, sign in (("DSO (receivables)", "dso", 1), ("DIO (inventory)", "dio", 1),
                            ("DPO (payables)", "dpo", -1)):
        t = df[["company", "sector", "fiscal_year"]].copy()
        t["component"] = comp
        t["days"] = sign * df[col]
        parts.append(t)
    return pd.concat(parts, ignore_index=True)
