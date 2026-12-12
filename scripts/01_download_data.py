"""Download the USAID SCMS Delivery History dataset.

The original publisher URL (data.usaid.gov) went offline in 2025, so this script
fetches the copy that the Internet Archive saved from the official URL on
2025-01-29. The file is the unmodified CSV that USAID published.

Usage:  python3 scripts/01_download_data.py
"""
import csv
import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "SCMS_Delivery_History_Dataset.csv"

OFFICIAL_URL = "https://data.usaid.gov/api/views/a3rc-nmf6/rows.csv?accessType=DOWNLOAD"
ARCHIVE_URL = f"https://web.archive.org/web/20250129185137id_/{OFFICIAL_URL}"


def main():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    if RAW.exists():
        print(f"Already downloaded: {RAW.relative_to(ROOT)}")
    else:
        for url in (OFFICIAL_URL, ARCHIVE_URL):
            try:
                print(f"Downloading {url}")
                with urllib.request.urlopen(url, timeout=120) as r:
                    RAW.write_bytes(r.read())
                break
            except Exception as exc:  # official site is offline -> fall back to the archive
                print(f"  failed ({exc.__class__.__name__}); trying next source")
        else:
            raise SystemExit("Could not download the dataset from any source.")

    with RAW.open(encoding="utf-8", newline="") as f:
        rows = sum(1 for _ in csv.reader(f)) - 1
    sha = hashlib.sha256(RAW.read_bytes()).hexdigest()[:16]
    print(f"{RAW.name}: {rows:,} line items, sha256 {sha}...")
    if rows != 10324:
        print("WARNING: expected 10,324 rows - the source file may have changed.")


if __name__ == "__main__":
    main()
