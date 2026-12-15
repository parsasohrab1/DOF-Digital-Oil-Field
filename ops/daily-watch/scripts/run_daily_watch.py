#!/usr/bin/env python3
"""SOGF/DOF daily product watch — smoke, deps, competitor/tech watch, scorecard, report."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WATCH_DIR = ROOT / "ops" / "daily-watch"
CONFIG_PATH = WATCH_DIR / "config" / "watch-sources.json"
SCORECARD = WATCH_DIR / "maturity-scorecard.md"
UA = os.environ.get(
    "WATCH_HTTP_USER_AGENT",
    "DOF-DailyWatch/1.0 (+https://github.com/parsasohrab1/DOF-Digital-Oil-Field)",
)


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 600) -> tuple[int, str]:
    try:
        p = subprocess.run(
            cmd,
            cwd=str(cwd or ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
        return p.returncode, out.strip()
    except Exception as e:  # noqa: BLE001
        return 1, f"{type(e).__name__}: {e}"


def section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip() if body.strip() else '_No output._'}\n"


def smoke_checks(skip_tests: bool) -> str:
    lines: list[str] = []
    # Syntax compile of backend python (dependency-light)
    py_files = list((ROOT / "backend").rglob("*.py"))
    # Cap to keep runtime reasonable
    sample = py_files[:200]
    code, out = run([sys.executable, "-m", "compileall", "-q", *[str(p) for p in sample]])
    lines.append(f"- compileall (sample {len(sample)}/{len(py_files)} files): {'OK' if code == 0 else 'FAIL'}")
    if code != 0:
        lines.append("```\n" + out[:2000] + "\n```")

    if skip_tests:
        lines.append("- pytest: skipped (--skip-tests)")
        return "\n".join(lines)

    # Prefer existing smoke tests if deps available
    req = ROOT / "requirements.txt"
    code_i, out_i = run(
        [sys.executable, "-m", "pip", "install", "-q", "-r", str(req)],
        timeout=900,
    )
    lines.append(f"- pip install -r requirements.txt: {'OK' if code_i == 0 else 'WARN/FAIL'}")
    if code_i != 0:
        lines.append("```\n" + out_i[:1500] + "\n```")
        lines.append("- pytest: skipped (dependency install failed)")
        return "\n".join(lines)

    env = os.environ.copy()
    env["SQLALCHEMY_DATABASE_URL"] = "sqlite:///./ci_smoke_daily.db"
    try:
        p = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "tests/test_command_control_service.py",
                "tests/test_data_ingestion_service.py",
                "-m",
                "not slow",
                "--maxfail=1",
                "--no-cov",
                "-q",
            ],
            cwd=str(ROOT / "backend"),
            capture_output=True,
            text=True,
            timeout=600,
            env=env,
        )
        lines.append(f"- pytest smoke subset: {'OK' if p.returncode == 0 else 'FAIL'} (exit {p.returncode})")
        tail = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()[-2500:]
        lines.append("```\n" + tail + "\n```")
    except Exception as e:  # noqa: BLE001
        lines.append(f"- pytest smoke subset: ERROR ({e})")
    return "\n".join(lines)


def dep_checks() -> str:
    lines: list[str] = []
    req_files = [
        ROOT / "requirements.txt",
        ROOT / "backend" / "shared" / "requirements.txt",
    ]
    for rf in req_files:
        if not rf.exists():
            continue
        code, out = run([sys.executable, "-m", "pip", "list", "--outdated", "--format=columns"], timeout=180)
        lines.append(f"### pip outdated (env after installs) — context `{rf.name}`")
        lines.append("```\n" + (out[:3000] if out else "none") + "\n```")
        break  # one env snapshot is enough

    # Lightweight audit: pip check
    code, out = run([sys.executable, "-m", "pip", "check"], timeout=120)
    lines.append(f"- pip check: {'OK' if code == 0 else 'ISSUES'}")
    if out:
        lines.append("```\n" + out[:2000] + "\n```")

    fe = ROOT / "frontend" / "web"
    if (fe / "package.json").exists():
        code, out = run(["npm", "outdated", "--json"], cwd=fe, timeout=180)
        # npm outdated returns non-zero when outdated pkgs exist
        lines.append("### npm outdated (frontend/web)")
        lines.append("```\n" + (out[:3000] if out else "{}") + "\n```")
        code_a, out_a = run(["npm", "audit", "--json"], cwd=fe, timeout=300)
        summary = out_a
        try:
            data = json.loads(out_a or "{}")
            vulns = data.get("metadata", {}).get("vulnerabilities", data.get("vulnerabilities", {}))
            summary = json.dumps(vulns, indent=2)[:2000]
        except json.JSONDecodeError:
            summary = (out_a or "")[:2000]
        lines.append("### npm audit summary")
        lines.append("```\n" + (summary or "n/a") + "\n```")
    else:
        lines.append("- frontend/web package.json not found; npm checks skipped")
    return "\n".join(lines)


def fetch(url: str, timeout: int = 25) -> tuple[bool, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(500_000)
            charset = resp.headers.get_content_charset() or "utf-8"
            return True, raw.decode(charset, errors="replace")
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"


def parse_feed_titles(xml_text: str, limit: int = 5) -> list[str]:
    titles: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return titles
    # RSS item/title or Atom entry/title
    for tag in ("item", "{http://www.w3.org/2005/Atom}entry"):
        for node in root.iter(tag):
            title_el = None
            for child in node:
                local = child.tag.split("}")[-1]
                if local == "title" and child.text:
                    title_el = child.text.strip()
                    break
            if title_el:
                titles.append(title_el)
            if len(titles) >= limit:
                return titles
    return titles


def html_title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.I | re.S)
    if not m:
        return "(no <title>)"
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200]


def competitor_watch(skip_network: bool) -> str:
    if skip_network:
        return "_Skipped (--skip-network)._"
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    lines: list[str] = [f"Config product: **{cfg.get('product')}**", ""]
    for comp in cfg.get("competitors", []):
        lines.append(f"### {comp.get('name')}")
        lines.append(comp.get("notes", ""))
        for feed in comp.get("feeds") or []:
            ok, body = fetch(feed)
            if not ok:
                lines.append(f"- feed `{feed}`: FAIL — {body}")
                continue
            titles = parse_feed_titles(body)
            if titles:
                lines.append(f"- feed `{feed}`:")
                for t in titles:
                    lines.append(f"  - {t}")
            else:
                lines.append(f"- feed `{feed}`: fetched, no titles parsed")
        for page in comp.get("pages") or []:
            ok, body = fetch(page)
            if not ok:
                lines.append(f"- page `{page}`: FAIL — {body}")
            else:
                lines.append(f"- page `{page}` title: {html_title(body)}")
        lines.append("")

    lines.append("### Technology feeds")
    for feed in cfg.get("tech_feeds", []):
        url = feed.get("url")
        ok, body = fetch(url)
        if not ok:
            lines.append(f"- {feed.get('name')} (`{url}`): FAIL — {body}")
            continue
        titles = parse_feed_titles(body)
        lines.append(f"- {feed.get('name')}:")
        for t in titles or ["(no titles)"]:
            lines.append(f"  - {t}")
    return "\n".join(lines)


def update_scorecard(day: str, smoke_ok: bool) -> str:
    text = SCORECARD.read_text(encoding="utf-8")
    text = re.sub(
        r"\*\*Last automated update:\*\*.*",
        f"**Last automated update:** {day} (UTC)",
        text,
        count=1,
    )
    note = f"- {day}: daily-watch ran; smoke compile/tests={'pass-ish' if smoke_ok else 'issues — see report'}."
    start, end = "<!-- DAILY_WATCH_LOG_START -->", "<!-- DAILY_WATCH_LOG_END -->"
    if start in text and end in text:
        pre, rest = text.split(start, 1)
        mid, post = rest.split(end, 1)
        # Keep last ~30 notes
        notes = [ln for ln in mid.strip().splitlines() if ln.strip()]
        notes.append(note)
        notes = notes[-30:]
        text = pre + start + "\n" + "\n".join(notes) + "\n" + end + post
    SCORECARD.write_text(text, encoding="utf-8")
    return note


def upsert_issue(report_md: str, day: str) -> str:
    """Upsert a single GitHub issue labelled daily-watch using gh if available."""
    if os.environ.get("SKIP_ISSUE") == "1":
        return "issue upsert skipped (SKIP_ISSUE=1)"
    # Ensure label exists (ignore failure)
    run(["gh", "label", "create", "daily-watch", "--color", "0E8A16", "--description", "Daily product watch"], timeout=60)
    code, existing = run(
        ["gh", "issue", "list", "--label", "daily-watch", "--state", "open", "--json", "number,title", "--limit", "20"],
        timeout=60,
    )
    issue_no = None
    if code == 0 and existing.strip():
        try:
            items = json.loads(existing)
            for it in items:
                if it.get("title") == "Daily product watch":
                    issue_no = it.get("number")
                    break
            if issue_no is None and items:
                issue_no = items[0].get("number")
        except json.JSONDecodeError:
            issue_no = None

    body = (
        f"Automated daily watch for **SOGF / DOF** — `{day}` UTC.\n\n"
        f"Latest report is attached as a workflow artifact; summary below.\n\n"
        f"{report_md[:60000]}"
    )
    if issue_no:
        code, out = run(
            ["gh", "issue", "edit", str(issue_no), "--body", body, "--title", "Daily product watch"],
            timeout=60,
        )
        return f"updated issue #{issue_no}: {'OK' if code == 0 else out[:500]}"
    code, out = run(
        [
            "gh",
            "issue",
            "create",
            "--title",
            "Daily product watch",
            "--label",
            "daily-watch",
            "--body",
            body,
        ],
        timeout=60,
    )
    return f"created issue: {'OK' if code == 0 else out[:500]}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", type=Path, default=WATCH_DIR / "reports")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--skip-network", action="store_true")
    ap.add_argument("--skip-issue", action="store_true")
    args = ap.parse_args()

    day = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    args.outdir.mkdir(parents=True, exist_ok=True)

    smoke = smoke_checks(skip_tests=args.skip_tests)
    smoke_ok = "FAIL" not in smoke.split("pytest")[0] and "pytest smoke subset: FAIL" not in smoke
    deps = dep_checks()
    watch = competitor_watch(skip_network=args.skip_network)
    note = update_scorecard(day, smoke_ok=smoke_ok)
    # Persist a copy of the updated scorecard beside the report (artifact),
    # without requiring a git push back to main.
    scorecard_copy = args.outdir / "maturity-scorecard.updated.md"
    scorecard_copy.write_text(SCORECARD.read_text(encoding="utf-8"), encoding="utf-8")

    report = "\n".join(
        [
            f"# Daily product watch — SOGF / DOF — {day} UTC",
            "",
            "Automated report. Not a field-readiness certificate.",
            "",
            section("Smoke / build checks", smoke),
            section("Dependency / security checks", deps),
            section("Competitor & technology watch", watch),
            section(
                "Maturity scorecard",
                f"Working copy updated at `{SCORECARD.relative_to(ROOT)}` "
                f"(artifact also has `maturity-scorecard.updated.md`).\n\n{note}",
            ),
        ]
    )
    report_path = args.outdir / f"daily-{day}.md"
    report_path.write_text(report, encoding="utf-8")
    latest = args.outdir / "latest.md"
    latest.write_text(report, encoding="utf-8")
    print(f"Wrote {report_path}")

    if args.skip_issue or os.environ.get("GITHUB_ACTIONS") != "true":
        print("Issue upsert skipped (local run or --skip-issue).")
    else:
        print(upsert_issue(report, day))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
