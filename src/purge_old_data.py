"""
GDPR storage limitation (Art. 5(1)(e)): delete saved readings older than N days.

  python src/purge_old_data.py            # keep last 30 days
  python src/purge_old_data.py --days 7
"""
# ---------------------------------------------------------------------------
# STEP 1: Imports and file location
# ---------------------------------------------------------------------------
import argparse
import csv
from datetime import datetime, timedelta, timezone

from mqtt_common import ROOT

DATA_FILE = ROOT / "data" / "readings.csv"     # the file written by dashboard.py --save


def main():
    # -----------------------------------------------------------------------
    # STEP 2: How many days of data to keep (default 30)
    # -----------------------------------------------------------------------
    parser = argparse.ArgumentParser(description="Delete readings past the retention period")
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()

    # Nothing saved yet -> nothing to do
    if not DATA_FILE.exists():
        print("No saved readings yet. Nothing to purge.")
        return

    # -----------------------------------------------------------------------
    # STEP 3: Work out the cut-off date and load all rows
    # -----------------------------------------------------------------------
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)   # e.g. now minus 30 days
    with DATA_FILE.open(newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames             # remember the column names
        rows = list(reader)

    # -----------------------------------------------------------------------
    # STEP 4: Keep only rows newer than the cut-off
    # -----------------------------------------------------------------------
    def recent(row):
        try:
            return datetime.fromisoformat(row["ts"]) >= cutoff
        except (ValueError, KeyError):
            return False  # unreadable timestamp: drop it rather than keep it forever

    kept = [r for r in rows if recent(r)]

    # -----------------------------------------------------------------------
    # STEP 5: Overwrite the file with only the kept rows ("w" = replace)
    # -----------------------------------------------------------------------
    with DATA_FILE.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(kept)

    print(f"Retention {args.days} days: kept {len(kept)}, deleted {len(rows) - len(kept)} rows")


if __name__ == "__main__":
    main()
