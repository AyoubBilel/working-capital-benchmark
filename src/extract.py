"""Turn the XBRL facts of each filing into one tidy row per company and fiscal year.

Each field has a list of candidate tags, tried in order. Companies use slightly different
IFRS tags (or their own extension tags) for the same line. The tag that was used is kept
next to every value, so each number can be traced back to the annual report.

Rules:
* Only facts without dimensions are used (the face of the financial statements), in EUR.
* A fiscal year is read from that year's own annual report (figures as first published).
  If that report is missing, the comparative column of the following year's report is used.
* Values are in EUR millions.
"""
import json
from datetime import date
from pathlib import Path

import pandas as pd

from .esef import COMPANIES

# field -> list of candidate tags (local names; any prefix matches extension tags too)
DURATION = {
    "revenue": ["Revenue", "RevenueFromContractsWithCustomers"],
    "cost_of_sales": ["CostOfSales"],
    "operating_costs": ["CurrentOperatingExpenseExcludingEmployeeProfitSharing"],  # SEB: P&L by nature
    "gross_profit": ["GrossProfit"],
    "operating_income": ["ProfitLossFromOperatingActivities",
                         # same line under the company's own tag (Saint-Gobain, Valeo since FY2023)
                         "ResultatOperationnelIncluantLaQuotePartDuResultatDesSocietesMisesEnEquivalenceOperationnelles",
                         "ResultatOperationnelYComprisLaQuotePartDansLesResultatsDesSocietesMisesEnEquivalence"],
    "net_income": ["ProfitLoss"],
    "operating_cash_flow": ["CashFlowsFromUsedInOperatingActivities"],
}
INSTANT = {
    "inventories": ["Inventories"],
    "trade_receivables": ["CurrentTradeReceivables", "TradeReceivables", "TradeAndOtherCurrentReceivables"],
    "trade_payables": ["TradeAndOtherCurrentPayablesToTradeSuppliers", "TradeAndOtherPayablesToTradeSuppliers",
                       "CurrentTradePayables", "TradeAndOtherCurrentPayables",
                       # Michelin splits suppliers into two lines (with / without reverse factoring)
                       "TradeAndOtherCurrentPayablesToTradeSuppliersNotUnderReverseFactoringAgreements"],
}
ADD_TO = {"TradeAndOtherCurrentPayablesToTradeSuppliersNotUnderReverseFactoringAgreements":
          "TradeAndOtherCurrentPayablesToTradeSuppliersUnderReverseFactoringAgreements"}


def _periods(period: str):
    """xBRL-JSON period -> ('duration', fiscal_year) or ('instant', fiscal_year)."""
    if "/" in period:
        a, b = (date.fromisoformat(x[:10]) for x in period.split("/"))
        if 360 <= (b - a).days <= 370 and a.month == 1 and a.day == 1:
            return "duration", a.year
        return None, None
    d = date.fromisoformat(period[:10])  # instants are the start of the next day
    return ("instant", d.year - 1) if (d.month, d.day) == (1, 1) else (None, None)


def read_filing(path: Path) -> dict:
    """{(kind, fy, local_name): (value_meur, full_concept)} for undimensioned EUR facts."""
    facts = json.loads(path.read_text(encoding="utf-8"))["facts"]
    out = {}
    for f in facts.values():
        dm = f["dimensions"]
        if f.get("value") is None or dm.get("unit") != "iso4217:EUR" or set(dm) - {"concept", "entity", "period", "unit"}:
            continue
        kind, fy = _periods(dm["period"])
        if kind is None:
            continue
        local = dm["concept"].split(":")[-1]
        try:
            out.setdefault((kind, fy, local), (float(f["value"]) / 1e6, dm["concept"]))
        except ValueError:
            continue
    return out


def _pick(facts, kind, fy, candidates):
    for c in candidates:
        if (kind, fy, c) in facts:
            v, concept = facts[(kind, fy, c)]
            if c in ADD_TO and (kind, fy, ADD_TO[c]) in facts:
                v2, concept2 = facts[(kind, fy, ADD_TO[c])]
                return v + v2, f"{concept} + {concept2}"
            return v, concept
    return None, None


def build_financials(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    index = json.loads((raw_dir / "index.json").read_text(encoding="utf-8"))
    by_company = {}
    for row in index:
        by_company.setdefault(row["company"], []).append(row)

    rows, lineage = [], []
    for company, filings in by_company.items():
        parsed = {int(f["period_end"][:4]): (f, read_filing(raw_dir / f["file"])) for f in filings}
        years = sorted({fy for _, facts in parsed.values() for (k, fy, _) in facts if k == "duration"})
        for fy in years:
            # own report first, then the next year's report (comparative column)
            sources = [parsed[y] for y in (fy, fy + 1) if y in parsed]
            if not sources:
                continue
            rec = {"company": company, "sector": COMPANIES[company][1], "fiscal_year": fy}
            for spec, kind in ((DURATION, "duration"), (INSTANT, "instant")):
                for field, cands in spec.items():
                    for filing, facts in sources:
                        v, concept = _pick(facts, kind, fy, cands)
                        if v is not None:
                            rec[field] = v
                            lineage.append({"company": company, "fiscal_year": fy, "field": field,
                                            "value_meur": round(v, 1), "xbrl_concept": concept,
                                            "annual_report": f"FY{filing['period_end'][:4]}",
                                            "source_url": filing["json_url"]})
                            break
            rows.append(rec)
    fin = pd.DataFrame(rows)
    # some early filings sign expenses as negatives
    for c in ("cost_of_sales", "operating_costs"):
        fin[c] = fin[c].abs()
    # Stellantis FY2020 is PSA alone, before the merger with FCA (January 2021): not comparable.
    fin = fin[~((fin["company"] == "Stellantis") & (fin["fiscal_year"] < 2021))]
    fin = derive(fin)
    keep = fin[["revenue", "inventories", "trade_receivables", "trade_payables"]].notna().all(axis=1)
    fin = fin[keep & fin["cost_base"].notna()].sort_values(["company", "fiscal_year"]).reset_index(drop=True)
    return fin, pd.DataFrame(lineage)


def derive(fin: pd.DataFrame) -> pd.DataFrame:
    """Fill the few gaps with transparent derivations and record which basis was used."""
    fin = fin.copy()
    # Cost base for DIO / DPO: cost of sales; SEB reports by nature, so its operating costs are used.
    fin["cost_base"] = fin["cost_of_sales"]
    fin["cost_basis"] = "Cost of sales"
    m = fin["cost_base"].isna() & fin["operating_costs"].notna()
    fin.loc[m, "cost_base"] = fin.loc[m, "operating_costs"]
    fin.loc[m, "cost_basis"] = "Operating costs (P&L by nature)"
    fin.loc[fin["cost_base"].isna(), "cost_basis"] = None

    fin["gross_profit"] = fin["gross_profit"].fillna(fin["revenue"] - fin["cost_of_sales"])
    return fin.drop(columns=["operating_costs"])
