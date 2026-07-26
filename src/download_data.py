"""
Download the two real-world datasets from NYC OpenData (Socrata SODA API).

  1. DOHMH Restaurant Inspection Results  -> data/raw/inspections.csv
     https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j
  2. Open Restaurant Applications         -> data/raw/open_restaurants.csv
     https://data.cityofnewyork.us/Transportation/Open-Restaurant-Applications/pitm-atqc

No API key is required for moderate usage. The inspections dataset has
~250K rows; we page through it with $limit/$offset. Use --max-rows to cap
the download (e.g. for a quick demo run).

Usage:
    python src/download_data.py                # full download
    python src/download_data.py --max-rows 50000
"""
import argparse
import csv
import io
import os
import sys
import urllib.request

DATASETS = {
    "inspections.csv":      "https://data.cityofnewyork.us/resource/43nn-pn8j.csv",
    "open_restaurants.csv": "https://data.cityofnewyork.us/resource/pitm-atqc.csv",
}
PAGE = 50000
RAW_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "raw")


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "bgu-dm-project/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8")


def download(name: str, base_url: str, max_rows: int | None) -> None:
    out_path = os.path.join(RAW_DIR, name)
    written = 0
    header = None
    with open(out_path, "w", newline="", encoding="utf-8") as out:
        writer = None
        offset = 0
        while True:
            limit = PAGE if max_rows is None else min(PAGE, max_rows - written)
            if limit <= 0:
                break
            url = f"{base_url}?$limit={limit}&$offset={offset}&$order=:id"
            print(f"  GET {url}")
            chunk = fetch(url)
            rows = list(csv.reader(io.StringIO(chunk)))
            if not rows:
                break
            if header is None:
                header = rows[0]
                writer = csv.writer(out)
                writer.writerow(header)
            body = rows[1:]
            if not body:
                break
            writer.writerows(body)
            written += len(body)
            offset += len(body)
            if len(body) < limit:
                break
    print(f"  -> {out_path}: {written} rows")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-rows", type=int, default=None,
                    help="cap rows per dataset (default: everything)")
    args = ap.parse_args()
    os.makedirs(RAW_DIR, exist_ok=True)
    for name, url in DATASETS.items():
        print(f"Downloading {name} ...")
        try:
            download(name, url, args.max_rows)
        except Exception as exc:  # noqa: BLE001
            print(f"  FAILED: {exc}", file=sys.stderr)
            sys.exit(1)
    print("Done.")


if __name__ == "__main__":
    main()
