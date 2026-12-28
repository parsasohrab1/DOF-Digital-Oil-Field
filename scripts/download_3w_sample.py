#!/usr/bin/env python3
"""Download a stratified sample of the Petrobras 3W oil-well dataset.

The full dataset is about 1.7 GB. This script keeps six instances per event
class, preferring real well files (``WELL-``) over simulated and hand-drawn
ones. License: CC BY 4.0. See ``data/real/3w/ATTRIBUTION.txt``.
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.client import IncompleteRead
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "real" / "3w"
CLASSES = list(range(10))
PER_CLASS = 6
RAW = "https://raw.githubusercontent.com/petrobras/3W/main/dataset/{cls}/{name}"


def _names(event_class: int) -> list[str]:
    payload = subprocess.check_output(
        [
            "gh",
            "api",
            f"repos/petrobras/3W/contents/dataset/{event_class}",
            "--jq",
            ".[].name",
        ],
        text=True,
    )
    return [line.strip() for line in payload.splitlines() if line.strip().endswith(".parquet")]


def _pick(names: list[str], count: int) -> list[tuple[str, str]]:
    groups = {
        "real": [name for name in names if name.startswith("WELL-")],
        "simulated": [name for name in names if name.startswith("SIMULATED")],
        "drawn": [name for name in names if name.startswith("DRAWN")],
    }
    chosen: list[tuple[str, str]] = []
    for origin, pool in groups.items():
        if len(chosen) >= count or not pool:
            continue
        need = count - len(chosen)
        if len(pool) <= need:
            picks = pool
        else:
            step = (len(pool) - 1) / max(need - 1, 1)
            indexes = sorted({int(round(i * step)) for i in range(need)})
            picks = [pool[index] for index in indexes]
        chosen.extend((origin, name) for name in picks)
    return chosen[:count]


def _download(event_class: int, origin: str, name: str) -> dict:
    destination = OUT / str(event_class) / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    url = RAW.format(cls=event_class, name=name)
    if destination.exists() and destination.stat().st_size > 1000:
        return {"class": event_class, "origin": origin, "file": name, "bytes": destination.stat().st_size, "cached": True}
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "dof-relevant-data"})
            with urllib.request.urlopen(request, timeout=180) as response:
                payload = response.read()
            if payload.startswith(b"version https://git-lfs.github.com"):
                raise RuntimeError(f"{name} is a Git LFS pointer, not the parquet payload")
            destination.write_bytes(payload)
            return {
                "class": event_class,
                "origin": origin,
                "file": name,
                "bytes": len(payload),
                "cached": False,
            }
        except (IncompleteRead, urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = exc
            if destination.exists():
                destination.unlink()
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"failed to download {name}") from last_error


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for event_class in CLASSES:
        for origin, name in _pick(_names(event_class), PER_CLASS):
            jobs.append((event_class, origin, name))
    records = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(_download, event_class, origin, name) for event_class, origin, name in jobs]
        for future in as_completed(futures):
            record = future.result()
            records.append(record)
            print(f"class {record['class']} {record['origin']:10} {record['file']} ({record['bytes']} bytes)")
    records.sort(key=lambda item: (item["class"], item["file"]))
    manifest = {
        "source": "https://github.com/petrobras/3W",
        "dataset_version": "2.0.0",
        "license": "CC BY 4.0",
        "citation": "Vargas et al., 3W dataset, Petrobras. https://github.com/petrobras/3W",
        "files": records,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (OUT / "ATTRIBUTION.txt").write_text(
        "\n".join(
            [
                "3W Dataset",
                "Source: https://github.com/petrobras/3W",
                "Version: 2.0.0",
                "License: Creative Commons Attribution 4.0 International (CC BY 4.0)",
                "https://creativecommons.org/licenses/by/4.0/",
                "Publisher: Petrobras",
                "This directory holds a stratified sample (six instances per event class),",
                "preferring real WELL-* files over simulated and hand-drawn instances.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    real = sum(1 for item in records if item["origin"] == "real")
    print(f"downloaded {len(records)} files ({real} real wells) -> {OUT}")


if __name__ == "__main__":
    main()
