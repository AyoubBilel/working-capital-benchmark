"""Download the companies' annual-report filings in ESEF / XBRL format.

Since 2021 every company listed in the EU must publish its annual financial report in ESEF:
the IFRS financial statements are tagged in XBRL. filings.xbrl.org collects these filings
and serves each one as xBRL-JSON, so the figures come straight from the annual reports,
with no copy-paste.
"""
import json
import time
import urllib.request
from pathlib import Path

API = "https://filings.xbrl.org"

# Legal Entity Identifiers (from the GLEIF registry) and sector used for peer comparisons.
COMPANIES = {
    "SEB":                ("969500WP61NBK098AC47", "Consumer goods"),
    "L'Oreal":            ("529900JI1GG6F7RKVI53", "Consumer goods"),
    "Danone":             ("969500KMUQ2B6CBAF162", "Consumer goods"),
    "Legrand":            ("969500XXRPGD7HCAFA90", "Building & electrical"),
    "Schneider Electric": ("969500A1YF1XUYYXS284", "Building & electrical"),
    "Saint-Gobain":       ("NFONVGN05Z0FMN5PEC35", "Building & electrical"),
    "Stellantis":         ("549300LKT9PW7ZIBDF31", "Automotive"),
    "Renault":            ("969500F7JLTX36OUI695", "Automotive"),
    "Valeo":              ("5493006IH2N2WMIBB742", "Automotive"),
    "Michelin":           ("549300SOSI58J6VIW052", "Automotive"),
}


def _get(url, tries=3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(url, timeout=180).read()
        except Exception:  # network hiccup: retry
            if i == tries - 1:
                raise
            time.sleep(3)


def download_filings(raw_dir: Path) -> list[dict]:
    """Fetch one xBRL-JSON file per company and fiscal year into raw_dir (cached)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    index = []
    for company, (lei, _) in COMPANIES.items():
        filings = json.loads(_get(f"{API}/api/entities/{lei}/filings"))["data"]
        latest = {}
        for f in filings:
            a = f["attributes"]
            if a.get("json_url") and (a["period_end"] not in latest or a["json_url"] > latest[a["period_end"]]["json_url"]):
                latest[a["period_end"]] = a
        for period_end, a in sorted(latest.items()):
            path = raw_dir / f"{lei}_{period_end}.json"
            if not path.exists():
                path.write_bytes(_get(API + a["json_url"]))
            index.append({"company": company, "lei": lei, "period_end": period_end,
                          "json_url": API + a["json_url"], "file": path.name})
            print(f"  {company:<20} {period_end}")
    (raw_dir / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    return index
