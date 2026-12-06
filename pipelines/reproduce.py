"""Regenerate all public pipeline outputs from scratch and verify byte-level identity.

Only generators present in this repository run here (no network calls, no private
``research/`` checkout). Each managed artifact is compared byte-for-byte against its
previous bytes; JSON files that embed volatile build metadata (``generated`` UTC
timestamps or ``git.commit``) are also compared canonically with those keys removed,
and every difference is reported explicitly.

Upstream files whose generators live in the owner's private repository are listed in
``MISSING_PRIVATE_GENERATORS`` and are NOT fabricated or silently skipped.

Usage: ``PYTHONPATH=pipelines uv run python pipelines/reproduce.py [--check] [--report PATH]``
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINES_DIR = Path(__file__).resolve().parent
if str(PIPELINES_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINES_DIR))

MANAGED_JSONS = [
    "apps/web/src/lib/data/channels-lite.json",
    "apps/web/static/data/comets/index.json",
    "apps/web/static/data/neo/validation_diameters.json",
    "apps/web/static/media/landing/landing-media.json",
    "apps/web/static/data/comets/3i-atlas/landing.json",
    "apps/web/static/data/comets/3i-atlas.json",
    "apps/web/static/data/comets/29p-schwassmann-wachmann.json",
    "apps/web/static/data/build.json",
]

MANAGED_MEDIA_DIRS = [
    "apps/web/static/media/landing",
    "apps/web/static/media/comets",
]

VOLATILE_KEYS = {
    ("generated",),
    ("git", "commit"),
}

PIPELINE_MODULES = [
    "channels_lite",
    "export_comets",
    "neo_validation_references",
    "landing_media",
    "landing_3i",
    "comet_pages",
    "build_info",
]

# Retained research CSV/JSON inputs whose upstream pixel-level generators live outside
# this public repository (documented in docs/audits/scientific-2026-11-15/provenance.json).
MISSING_PRIVATE_GENERATORS = [
    {
        "script": "research/11_band_physical.py",
        "outputs": [
            "data/derived/comets/3I_aug2025_physical.json",
            "data/derived/comets/spectra/*.csv",
        ],
        "status": "absent_from_repo",
    },
    {
        "script": "research/13_census_physical.py",
        "outputs": [
            "data/derived/comets/co2_census_physical.csv",
            "data/derived/comets/co_census_final.csv",
            "data/derived/comets/h2o_census.csv",
            "data/derived/comets/q_vs_aperture.csv",
        ],
        "status": "absent_from_repo",
    },
    {
        "script": "research/feasibility/neatm.py",
        "outputs": [
            "apps/web/static/data/neo/index.json",
            "apps/web/static/data/neo/*.json",
        ],
        "status": "absent_from_repo",
    },
    {
        "script": "research/feasibility/neo_cv_psf.py",
        "outputs": [
            "apps/web/static/data/neo/validation.json",
        ],
        "status": "absent_from_repo",
    },
    {
        "script": "research/28_export_static.py",
        "outputs": [
            "apps/web/static/data/targets/*",
            "apps/web/static/data/calibration.json",
        ],
        "status": "absent_from_repo",
    },
]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _collect_managed_files() -> list[Path]:
    paths: list[Path] = [ROOT / rel for rel in MANAGED_JSONS]
    seen = set(paths)
    for rel_dir in MANAGED_MEDIA_DIRS:
        directory = ROOT / rel_dir
        if not directory.is_dir():
            continue
        for file in sorted(directory.glob("*.webp")):
            if file not in seen:
                seen.add(file)
                paths.append(file)
    return paths


def _collect_diffs(old: object, new: object, prefix: tuple[str, ...] = ()) -> list[dict]:
    if type(old) is not type(new):
        return [{"path": ".".join(prefix), "before": old, "after": new, "volatile": prefix in VOLATILE_KEYS}]
    if isinstance(old, dict):
        diffs = []
        for key in sorted(set(old) | set(new)):
            path = prefix + (str(key),)
            if key not in old or key not in new:
                diffs.append({"path": ".".join(path), "before": old.get(key), "after": new.get(key), "volatile": path in VOLATILE_KEYS})
            else:
                diffs.extend(_collect_diffs(old[key], new[key], path))
        return diffs
    if isinstance(old, list):
        if len(old) != len(new):
            return [{"path": ".".join(prefix), "before_len": len(old), "after_len": len(new), "volatile": False}]
        diffs = []
        for idx, (a, b) in enumerate(zip(old, new)):
            diffs.extend(_collect_diffs(a, b, prefix + (f"[{idx}]",)))
        return diffs
    if old != new:
        return [{"path": ".".join(prefix), "before": old, "after": new, "volatile": prefix in VOLATILE_KEYS}]
    return []


def verify(restore: bool = False) -> dict:
    """Run all public pipelines, compare bytes, explain differences, and return report."""
    managed = _collect_managed_files()
    before: dict[Path, bytes] = {p: p.read_bytes() for p in managed if p.is_file()}

    try:
        for mod_name in PIPELINE_MODULES:
            subprocess.run(
                [sys.executable, str(PIPELINES_DIR / f"{mod_name}.py")],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )

        after_paths = sorted(set(managed) | set(_collect_managed_files()))
        entries = []
        counts = {"byte_identical": 0, "volatile_only": 0, "content_diff": 0}

        for path in after_paths:
            rel = path.relative_to(ROOT).as_posix()
            old_bytes = before.get(path)
            new_bytes = path.read_bytes() if path.is_file() else None
            if old_bytes == new_bytes and old_bytes is not None:
                counts["byte_identical"] += 1
                entries.append({
                    "path": rel,
                    "status": "byte_identical",
                    "bytes": len(new_bytes),
                    "sha256": _sha256(new_bytes),
                    "diffs": [],
                })
                continue

            if old_bytes is not None and new_bytes is not None and path.suffix == ".json":
                diffs = _collect_diffs(json.loads(old_bytes), json.loads(new_bytes))
                if diffs and all(d["volatile"] for d in diffs):
                    counts["volatile_only"] += 1
                    entries.append({
                        "path": rel,
                        "status": "volatile_only",
                        "bytes_before": len(old_bytes),
                        "bytes_after": len(new_bytes),
                        "sha256_before": _sha256(old_bytes),
                        "sha256_after": _sha256(new_bytes),
                        "diffs": diffs,
                    })
                    continue
                counts["content_diff"] += 1
                entries.append({
                    "path": rel,
                    "status": "content_diff",
                    "bytes_before": len(old_bytes),
                    "bytes_after": len(new_bytes),
                    "diffs": diffs,
                })
                continue

            counts["content_diff"] += 1
            entries.append({
                "path": rel,
                "status": "content_diff",
                "bytes_before": None if old_bytes is None else len(old_bytes),
                "bytes_after": None if new_bytes is None else len(new_bytes),
                "sha256_before": None if old_bytes is None else _sha256(old_bytes),
                "sha256_after": None if new_bytes is None else _sha256(new_bytes),
                "diffs": [{"path": "<binary>", "volatile": False}],
            })

        return {
            "pipelines_executed": list(PIPELINE_MODULES),
            "counts": counts,
            "missing_private_generators": MISSING_PRIVATE_GENERATORS,
            "files": entries,
        }
    finally:
        if restore:
            for path, raw in before.items():
                path.write_bytes(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify outputs and restore prior files afterward.")
    parser.add_argument("--report", type=Path, help="Optional JSON path to write the full verification report.")
    args = parser.parse_args(argv)

    report = verify(restore=args.check)
    counts = report["counts"]
    print(
        f"reproduce: {counts['byte_identical']} byte_identical, "
        f"{counts['volatile_only']} volatile_only, {counts['content_diff']} content_diff"
    )
    for entry in report["files"]:
        if entry["status"] != "byte_identical":
            print(f"  [{entry['status']}] {entry['path']}: {entry['diffs']}")
    print("missing private upstream generators (not in this repo):")
    for item in report["missing_private_generators"]:
        print(f"  - {item['script']} -> {', '.join(item['outputs'])}")

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    return 1 if counts["content_diff"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
