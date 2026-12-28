#!/usr/bin/env python3
"""Download public production datasets for DOF maturity-level-5 validation.

Primary: UK NSTA UKCS PPRS field monthly production (ArcGIS Hub CSV export).
External: US EIA monthly crude oil field production by jurisdiction (XLS).

These sources are intentionally distinct from Petrobras 3W, Equinor Volve,
and Norwegian NOD/SODIR datasets used by sibling products (iLift / OGIM /
declinecal framing).
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "download_manifest.json"

SOURCES = {
    "nsta_pprs": {
        "filename": "nsta_ukcs_pprs_field_production.csv",
        "url": (
            "https://open-data-ukcs-transition.hub.arcgis.com/api/download/v1/"
            "items/dd38204275a04618ab7ddd00f87224e3/csv?layers=0"
        ),
        "licence": "Open Government Licence v3.0 (UK public sector / NSTA open data)",
        "publisher": "North Sea Transition Authority (NSTA)",
        "role": "primary",
        "description": "UKCS hydrocarbon field production reports (PPRS) monthly points",
    },
    "eia_crude": {
        "filename": "eia_pet_crd_crpdn_adc_mbbl_m.xls",
        "url": "https://www.eia.gov/dnav/pet/xls/PET_CRD_CRPDN_ADC_MBBL_M.xls",
        "licence": "U.S. government work / public domain (EIA)",
        "publisher": "U.S. Energy Information Administration",
        "role": "external",
        "description": "Monthly crude oil field production by PAD / state (thousand barrels)",
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "dof-maturity5-validation/1.0 (research; reproducible)"},
    )
    with urllib.request.urlopen(request, timeout=300) as response, destination.open("wb") as out:
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    downloaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # Reuse a checked-in/cache copy only when it matches the previously
    # recorded SHA-256. This keeps CI reproducible when a public publisher
    # rate-limits or blocks automated downloads (for example EIA HTTP 403),
    # without substituting synthetic or unverified data.
    try:
        previous_manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        previous_manifest = {}

    entries = {}
    for key, meta in SOURCES.items():
        path = RAW / meta["filename"]
        previous = previous_manifest.get(key, {})
        expected_digest = previous.get("sha256")
        reused = False

        if path.is_file() and expected_digest:
            actual_digest = sha256_file(path)
            if actual_digest == expected_digest:
                reused = True
                print(f"reusing verified {key} -> {path}")
            else:
                print(f"cached {key} checksum mismatch; downloading a fresh copy")

        if not reused:
            print(f"downloading {key} -> {path}")
            download(meta["url"], path)

        digest = sha256_file(path)
        if reused and digest != expected_digest:
            raise RuntimeError(f"Cached dataset checksum changed for {key}")

        entries[key] = {
            **meta,
            "path": str(path.relative_to(ROOT)).replace("\\", "/"),
            "bytes": path.stat().st_size,
            "sha256": digest,
            "downloaded_at_utc": (
                previous.get("downloaded_at_utc", downloaded_at) if reused else downloaded_at
            ),
        }
        print(f"  bytes={path.stat().st_size} sha256={digest}")
    MANIFEST.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    print(f"manifest: {MANIFEST}")


if __name__ == "__main__":
    main()
