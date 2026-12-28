#!/usr/bin/env python3
"""Download a bounded subset of the Petrobras 3W offshore-well dataset.

The full repository is about 3 GB. This script keeps a few real instances per
event class so the DOF models can be validated in a relevant environment
(TRL 5) without inventing the sensor values. License of the dataset: CC BY 4.0.
Source: https://github.com/petrobras/3W
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "relevant" / "3w"
API = "https://api.github.com/repos/petrobras/3W/contents/dataset"
# Normal operation plus one undesirable-event family each.
# Counts stay small on purpose: each parquet is a real multi-hour well record.
PER_CLASS = {0: 10, 1: 4, 2: 4, 3: 4, 4: 4, 5: 4, 6: 4, 7: 4, 8: 4, 9: 4}
MAX_BYTES = 3_200_000


def _get_json(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "dof-trl5", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def _pick(entries: list, limit: int) -> list:
    """Prefer different wells, and skip anything too large to be a sample."""
    chosen = []
    seen_wells = set()
    parquet = [
        item
        for item in entries
        if str(item.get("name", "")).endswith(".parquet")
        and str(item.get("name", "")).startswith("WELL-")
    ]
    parquet.sort(key=lambda item: item.get("name", ""))
    for item in parquet:
        if item.get("size", 0) > MAX_BYTES:
            continue
        well = item["name"].split("_", 1)[0]
        if well in seen_wells:
            continue
        seen_wells.add(well)
        chosen.append(item)
        if len(chosen) >= limit:
            return chosen
    for item in parquet:
        if item in chosen or item.get("size", 0) > MAX_BYTES:
            continue
        chosen.append(item)
        if len(chosen) >= limit:
            break
    return chosen


def main() -> None:
    manifest = []
    for label, limit in PER_CLASS.items():
        entries = _get_json(f"{API}/{label}")
        picked = _pick(entries, limit)
        folder = OUT / str(label)
        folder.mkdir(parents=True, exist_ok=True)
        print(f"class {label}: {len(picked)} files")
        for item in picked:
            destination = folder / item["name"]
            if not destination.exists() or destination.stat().st_size != item["size"]:
                urllib.request.urlretrieve(item["download_url"], destination)
            manifest.append(
                {
                    "class_label": label,
                    "name": item["name"],
                    "bytes": item["size"],
                    "source": item["download_url"],
                    "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
                }
            )
            print(f"  {item['name']} ({item['size']} bytes)")
    manifest_path = OUT / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "dataset": "Petrobras 3W",
                "version": "2.0.0",
                "license": "CC BY 4.0",
                "upstream": "https://github.com/petrobras/3W",
                "files": manifest,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"manifest: {manifest_path}")


if __name__ == "__main__":
    main()
