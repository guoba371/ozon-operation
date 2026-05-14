#!/usr/bin/env python3
"""Export Ozon campaign board tables as CSV files for Feishu Bitable import."""

from __future__ import annotations

import csv
from pathlib import Path

from create_feishu_bitable import (
    content_schedule,
    lead_records,
    live_records,
    moments_records,
    review_records,
)


TABLES = {
    "内容排期.csv": content_schedule(),
    "公开课排期.csv": live_records(),
    "私域线索.csv": lead_records(),
    "朋友圈模板.csv": moments_records(),
    "每周复盘.csv": review_records(),
}


def main() -> int:
    output_dir = Path("feishu-bitable-csv")
    output_dir.mkdir(exist_ok=True)

    for filename, records in TABLES.items():
        path = output_dir / filename
        if not records:
            continue
        fieldnames = list(records[0].keys())
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)
        print(path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
