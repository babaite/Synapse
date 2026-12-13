#!/usr/bin/env python3
"""Build the GitHub Pages copy of the leaderboard under docs/.

Without --fetch the six committed fallback snapshots are used. With --fetch the
existing Python fetchers are run first; any source that fails falls back to the
snapshot. The generated docs/ tree is pure static files.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DOCS_DIR = BASE_DIR / "docs"
FALLBACK_DIR = BASE_DIR / "fallback"
ASSETS_DIR = BASE_DIR / "assets"
KEYS = ["aa", "oc", "hf", "lmsys", "livebench", "superclue"]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_source(key: str, fetch: bool) -> dict:
    if fetch:
        try:
            sys.path.insert(0, str(BASE_DIR))
            import server  # noqa: PLC0415 - imported only for live builds

            return server.get_ranking(key, force=True)
        except Exception as exc:  # keep the page publishable when a source blocks CI
            print(f"fetch {key} failed: {exc}; using fallback", file=sys.stderr)
    return read_json(FALLBACK_DIR / f"{key}.json")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true", help="refresh sources before writing docs")
    args = parser.parse_args()

    if DOCS_DIR.exists():
        shutil.rmtree(DOCS_DIR)
    (DOCS_DIR / "api" / "rankings").mkdir(parents=True)
    (DOCS_DIR / "assets").mkdir(parents=True)

    index_html = (BASE_DIR / "index.html").read_text(encoding="utf-8")
    marker = '<script src="assets/Sortable.min.js"></script>'
    if marker not in index_html:
        raise SystemExit("Sortable script marker not found in index.html")
    index_html = index_html.replace(
        marker,
        '<script>window.__STATIC_MODE__ = true;</script>\n' + marker,
        1,
    )
    (DOCS_DIR / "index.html").write_text(index_html, encoding="utf-8")

    for name in ("Sortable.min.js", "favicon.svg"):
        source = ASSETS_DIR / name
        if source.exists():
            shutil.copy2(source, DOCS_DIR / "assets" / name)

    shutil.copy2(BASE_DIR / "VERSION", DOCS_DIR / "VERSION")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")

    sources = {}
    for key in KEYS:
        payload = load_source(key, args.fetch)
        out = DOCS_DIR / "api" / "rankings" / f"{key}.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        endpoint = str(payload.get("endpoint") or "").strip()
        sources[key] = {
            "title": payload.get("title") or key,
            "endpoint": endpoint,
            "override": "",
            "defaultEndpoint": endpoint,
        }
        print(f"wrote {out.relative_to(DOCS_DIR)} ({len(payload.get('items', []))} items)")

    config = {
        "sources": sources,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (DOCS_DIR / "api" / "source-config.json").write_text(
        json.dumps(config, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    print(f"static site ready: {DOCS_DIR}")


if __name__ == "__main__":
    main()
