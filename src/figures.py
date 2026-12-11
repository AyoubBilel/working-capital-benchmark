"""Static charts for the README (the interactive version is the Power BI dashboard)."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BLUE, ORANGE, AQUA, RED, GREY, INK, LIGHT = "#257de0", "#f47230", "#00b894", "#dc3c3d", "#666666", "#191919", "#d9d9d9"
SECTOR_COLORS = {"Consumer goods": BLUE, "Building & electrical": ORANGE, "Automotive": AQUA}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": LIGHT, "axes.labelcolor": GREY,
    "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left", "axes.spines.top": False,
    "axes.spines.right": False, "xtick.color": GREY, "ytick.color": GREY, "axes.grid": True,
    "grid.color": "#eeeeee", "figure.dpi": 110, "savefig.bbox": "tight", "legend.frameon": False,
})


def _save(fig, out: Path, name: str):
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / name, dpi=150)
    plt.close(fig)


def ccc_decomposition(df: pd.DataFrame, year: int, out: Path):
    d = df[df.fiscal_year == year].sort_values("ccc")
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(9, 5.2))
    ax.barh(y, d.dso, color=BLUE, label="DSO (receivables)")
    ax.barh(y, d.dio, left=d.dso, color=AQUA, label="DIO (inventory)")
    ax.barh(y, -d.dpo, color=ORANGE, label="DPO (payables, financed by suppliers)")
    ax.scatter(d.ccc, y, color=INK, zorder=3, s=36, label="Cash conversion cycle")
    for yi, v in zip(y, d.ccc):
        ax.annotate(f"{v:.0f} d", (max(v, 0) + 4 if v >= 0 else 4, yi), va="center", fontsize=9, color=INK,
                    fontweight="bold")
    ax.axvline(0, color=INK, lw=0.8)
    ax.set_yticks(y, d.company)
    ax.set_xlabel("days")
    ax.set_title(f"Cash conversion cycle = DSO + DIO - DPO (FY{year})")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(axis="y", visible=False)
    _save(fig, out, "01_ccc_decomposition.png")


def ccc_trend(df: pd.DataFrame, out: Path):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
    for ax, (sector, g) in zip(axes, df.groupby("sector", sort=False)):
        for i, (company, c) in enumerate(g.groupby("company")):
            ax.plot(c.fiscal_year, c.ccc, marker="o", ms=4, lw=2,
                    color=[BLUE, ORANGE, AQUA, RED][i], label=company)
        ax.axhline(0, color=INK, lw=0.8)
        ax.set_title(sector)
        ax.set_xticks(sorted(df.fiscal_year.unique()))
        ax.legend(fontsize=8, loc="upper left")
    axes[0].set_ylabel("cash conversion cycle (days)")
    fig.suptitle("Cash conversion cycle over time, by sector", x=0.06, y=1.04, ha="left", fontweight="bold")
    _save(fig, out, "02_ccc_trend.png")


def heatmap(df: pd.DataFrame, year: int, out: Path):
    d = df[df.fiscal_year == year].set_index("company").sort_values("ccc")
    cols = ["dso", "dio", "dpo", "ccc"]
    vals = d[cols].to_numpy()
    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    # colour by distance from the column median; for DPO higher is better, so flip it
    z = (vals - np.median(vals, axis=0)) / vals.std(axis=0)
    z[:, 2] *= -1
    ax.imshow(z, cmap="RdBu_r", vmin=-2.2, vmax=2.2, aspect="auto")
    for i in range(vals.shape[0]):
        for j in range(vals.shape[1]):
            ax.text(j, i, f"{vals[i, j]:.0f}", ha="center", va="center", fontsize=9,
                    color="white" if abs(z[i, j]) > 1.3 else INK)
    ax.set_xticks(range(4), ["DSO", "DIO", "DPO", "CCC"])
    ax.set_yticks(range(len(d)), d.index)
    ax.grid(False)
    ax.set_title(f"Working-capital days, FY{year}\n(red = more cash tied up than the panel median)", fontsize=11)
    _save(fig, out, "03_wc_heatmap.png")


def margin_vs_ccc(df: pd.DataFrame, year: int, out: Path):
    d = df[df.fiscal_year == year]
    fig, ax = plt.subplots(figsize=(8, 5))
    for sector, g in d.groupby("sector"):
        ax.scatter(g.ccc, g.operating_margin * 100, s=g.revenue / 250, color=SECTOR_COLORS[sector], alpha=0.8,
                   label=sector, edgecolor="white")
        for _, r in g.iterrows():
            ax.annotate(r.company, (r.ccc, r.operating_margin * 100), xytext=(6, 4), textcoords="offset points",
                        fontsize=9)
    ax.axvline(0, color=INK, lw=0.8)
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xlabel("cash conversion cycle (days)")
    ax.set_ylabel("operating margin (%)")
    ax.set_title(f"Profitability vs cash tied up in operations (FY{year}, bubble = revenue)")
    leg = ax.legend(fontsize=8, loc="lower right")
    for h in leg.legend_handles:
        h.set_sizes([60])
    _save(fig, out, "04_margin_vs_ccc.png")


def cash_opportunity(df: pd.DataFrame, year: int, out: Path):
    d = df[df.fiscal_year == year].sort_values("cash_opportunity")
    d = d[d.cash_opportunity > 0]
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    left = np.zeros(len(d))
    for col, colr, lab in (("cash_opportunity_dso", BLUE, "collect faster (DSO)"),
                           ("cash_opportunity_dio", AQUA, "hold less stock (DIO)"),
                           ("cash_opportunity_dpo", ORANGE, "pay suppliers later (DPO)")):
        ax.barh(y, d[col] / 1000, left=left, color=colr, label=lab)
        left += d[col].to_numpy() / 1000
    for yi, v in zip(y, d.cash_opportunity):
        ax.annotate(f"€{v / 1000:.1f}bn", (v / 1000 + 0.05, yi), va="center", fontsize=9, fontweight="bold")
    ax.set_yticks(y, d.company)
    ax.set_xlabel("€ billion")
    ax.set_title(f"Cash released if each lever reached its sector median (FY{year})")
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(axis="y", visible=False)
    _save(fig, out, "05_cash_opportunity.png")


def margins_trend(df: pd.DataFrame, out: Path):
    fig, ax = plt.subplots(figsize=(9, 4.6))
    piv = df.pivot(index="fiscal_year", columns="company", values="operating_margin") * 100
    colors = plt.cm.tab10(np.linspace(0, 1, 10))
    for (company, s), c in zip(piv.items(), colors):
        ax.plot(s.index, s, marker="o", ms=3, lw=1.8, label=company, color=c)
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_ylabel("operating margin (%)")
    ax.set_title("Operating margin by company")
    ax.legend(fontsize=8, ncol=2, loc="lower left")
    _save(fig, out, "06_operating_margin_trend.png")


def all_figures(df: pd.DataFrame, year: int, out: Path):
    ccc_decomposition(df, year, out)
    ccc_trend(df, out)
    heatmap(df, year, out)
    margin_vs_ccc(df, year, out)
    cash_opportunity(df, year, out)
    margins_trend(df, out)
