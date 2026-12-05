"""Validate GAVO gaia.dr3lite against ESA gaiadr3.gaia_source across diverse sky cones.

Compares source counts, matched source IDs, ICRS positions, proper motions and G magnitudes.
If ESA TAP is down or times out, records the failure without aborting remaining cones.

Usage:
    uv run python experiments/validate_gaia_gavo.py \
        --out docs/verification/gaia-gavo-validation-2026-12-05.json
"""

import argparse
import csv
import io
import json
import time
from datetime import UTC, datetime

import httpx
import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord

ESA = ("https://gea.esac.esa.int/tap-server/tap/sync", "gaiadr3.gaia_source")
GAVO = ("https://dc.zah.uni-heidelberg.de/tap/sync", "gaia.dr3lite")


def build_cones():
    gal_plane = SkyCoord(l=60.0 * u.deg, b=0.0 * u.deg, frame="galactic").icrs
    baade = SkyCoord(l=1.0 * u.deg, b=-3.9 * u.deg, frame="galactic").icrs
    return [
        {"name": "galactic_plane_l60_b0", "kind": "galactic_plane", "ra": round(float(gal_plane.ra.deg), 6), "dec": round(float(gal_plane.dec.deg), 6), "radius": 0.05, "gmax": 19.0},
        {"name": "baades_window_dense", "kind": "dense", "ra": round(float(baade.ra.deg), 6), "dec": round(float(baade.dec.deg), 6), "radius": 0.05, "gmax": 19.0},
        {"name": "m31_core", "kind": "dense_extragalactic", "ra": 10.684708, "dec": 41.26875, "radius": 0.1, "gmax": 19.0},
        {"name": "barnard_high_pm", "kind": "high_pm", "ra": 269.446268, "dec": 4.768204, "radius": 0.1, "gmax": 19.0},
        {"name": "cosmos_high_lat", "kind": "high_latitude", "ra": 150.119167, "dec": 2.205833, "radius": 0.15, "gmax": 19.0},
        {"name": "eps_indi_south", "kind": "southern_sky", "ra": 331.096669, "dec": -56.800649, "radius": 0.15, "gmax": 19.0},
    ]


def query_provider(client, endpoint, table, ra, dec, radius, gmax):
    adql = (
        f"SELECT source_id,ra,dec,pmra,pmdec,parallax,phot_g_mean_mag FROM {table} "
        f"WHERE 1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra},{dec},{radius})) "
        f"AND phot_g_mean_mag<{float(gmax)}"
    )
    t0 = time.perf_counter()
    try:
        response = client.get(
            endpoint,
            params={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "MAXREC": "100001", "QUERY": adql},
        )
        elapsed = round(time.perf_counter() - t0, 3)
        if response.status_code != 200:
            return None, {"status": response.status_code, "s": elapsed, "error": f"HTTP {response.status_code}"}
        reader = csv.DictReader(io.StringIO(response.text))
        required = {"source_id", "ra", "dec", "pmra", "pmdec", "parallax", "phot_g_mean_mag"}
        if not required.issubset(reader.fieldnames or []):
            return None, {"status": 200, "s": elapsed, "error": "Invalid CSV schema"}
        rows = {}
        for row in reader:
            rows[row["source_id"]] = {
                "ra": float(row["ra"]),
                "dec": float(row["dec"]),
                "pmra": float(row["pmra"]) if row["pmra"] not in ("", None) else None,
                "pmdec": float(row["pmdec"]) if row["pmdec"] not in ("", None) else None,
                "g": float(row["phot_g_mean_mag"]),
            }
        return rows, {"status": 200, "s": elapsed, "count": len(rows)}
    except (httpx.HTTPError, ValueError, TypeError, csv.Error) as exc:
        return None, {"status": 0, "s": round(time.perf_counter() - t0, 3), "error": f"{type(exc).__name__}: {exc}"}


def compare(esa_rows, gavo_rows):
    common = sorted(set(esa_rows) & set(gavo_rows))
    if not common:
        return {"common": 0, "only_esa": len(esa_rows), "only_gavo": len(gavo_rows)}
    pos_diffs_mas = []
    pmra_diffs = []
    pmdec_diffs = []
    g_diffs = []
    pm_null_mismatches = 0
    for sid in common:
        e, g = esa_rows[sid], gavo_rows[sid]
        dra = (e["ra"] - g["ra"]) * np.cos(np.deg2rad(0.5 * (e["dec"] + g["dec"])))
        ddec = e["dec"] - g["dec"]
        pos_diffs_mas.append(float(np.hypot(dra, ddec) * 3600.0 * 1000.0))
        g_diffs.append(abs(e["g"] - g["g"]))
        if (e["pmra"] is None) != (g["pmra"] is None) or (e["pmdec"] is None) != (g["pmdec"] is None):
            pm_null_mismatches += 1
        if e["pmra"] is not None and g["pmra"] is not None:
            pmra_diffs.append(abs(e["pmra"] - g["pmra"]))
        if e["pmdec"] is not None and g["pmdec"] is not None:
            pmdec_diffs.append(abs(e["pmdec"] - g["pmdec"]))
    return {
        "common": len(common),
        "only_esa": len(esa_rows) - len(common),
        "only_gavo": len(gavo_rows) - len(common),
        "max_pos_diff_mas": round(max(pos_diffs_mas), 6),
        "median_pos_diff_mas": round(float(np.median(pos_diffs_mas)), 6),
        "pm_compared": len(pmra_diffs),
        "pm_null_mismatches": pm_null_mismatches,
        "max_pmra_diff_masyr": round(max(pmra_diffs), 6) if pmra_diffs else None,
        "max_pmdec_diff_masyr": round(max(pmdec_diffs), 6) if pmdec_diffs else None,
        "max_g_diff_mag": round(max(g_diffs), 6),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="docs/verification/gaia-gavo-validation-2026-12-05.json")
    args = parser.parse_args()

    cones = build_cones()
    results = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for cone in cones:
            esa_rows, esa_meta = query_provider(client, *ESA, cone["ra"], cone["dec"], cone["radius"], cone["gmax"])
            gavo_rows, gavo_meta = query_provider(client, *GAVO, cone["ra"], cone["dec"], cone["radius"], cone["gmax"])
            comp = compare(esa_rows, gavo_rows) if (esa_rows is not None and gavo_rows is not None) else None
            entry = {**cone, "esa": esa_meta, "gavo": gavo_meta, "comparison": comp}
            results.append(entry)
            print(
                f"{cone['name']:24s}  ESA={esa_meta.get('count', esa_meta.get('error'))} ({esa_meta['s']}s)  "
                f"GAVO={gavo_meta.get('count', gavo_meta.get('error'))} ({gavo_meta['s']}s)  comp={comp}",
                flush=True,
            )

    report = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "esa_endpoint": ESA[0],
        "esa_table": ESA[1],
        "gavo_endpoint": GAVO[0],
        "gavo_table": GAVO[1],
        "cones_tested": len(results),
        "cones_both_ok": sum(1 for r in results if r["comparison"] is not None),
        "cones": results,
    }
    with open(args.out, "w") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
