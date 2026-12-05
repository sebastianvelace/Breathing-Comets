"""Add SPHEREx exposures published after the frozen index, as separate update files.

The challenge snapshot (``data/spherex_exposures_d456_dr1_qr3.parquet`` with 809,593 D4–D6 rows
and ``data/spherex_s3_keys_compact.npz`` with 1,630,148 keys) is never modified: the reference
tests pin it. New exposures go to two append-only files that the API loads on top of it:

* ``data/spherex_exposures_update.parquet``: same columns as the base index.
* ``data/spherex_s3_keys_update.npz``: same layout as the base key index.

Steps:

1. IRSA ObsCore (``spherex.obscore``) gives each D4–D6 exposure that starts after the newest
   indexed one, with its collection, start time and footprint polygon. D1–D3 reuse the footprint
   of their pair (D1↔D4, D2↔D5, D3↔D6), as the base index does.
2. The public S3 bucket is listed for each new week, so every key names an object that exists.
3. A row is added only when the keys of both detectors of its pair exist.

Rerunning the script only adds what IRSA published since the previous run.

Usage: ``uv run python pipelines/refresh_index.py [--dry-run]``
"""

import argparse
import csv
import io
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import httpx
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
BASE_INDEX = ROOT / "data/spherex_exposures_d456_dr1_qr3.parquet"
BASE_KEYS = ROOT / "data/spherex_s3_keys_compact.npz"
UPDATE_INDEX = ROOT / "data/spherex_exposures_update.parquet"
UPDATE_KEYS = ROOT / "data/spherex_s3_keys_update.npz"
TAP = "https://irsa.ipac.caltech.edu/TAP/sync"
BUCKET = "https://nasa-irsa-spherex.s3.us-east-1.amazonaws.com/"
NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
KEY = re.compile(r"^(?P<dir>[a-z0-9]+/level2/[^/]+/[^/]+)/(?P<det>[1-6])/"
                 r"level2_(?P<obs>.+)D(?P=det)_spx_[^/]+\.fits$")
COLUMNS = ["obs_id", "coll", "det", "t_min", *[f"c{i}" for i in range(8)]]


def obscore_rows(after):
    query = ("SELECT obs_id, obs_collection, t_min, energy_bandpassname, s_region FROM spherex.obscore "
             f"WHERE t_min > {after!r} AND energy_bandpassname IN ('SPHEREx-D4','SPHEREx-D5','SPHEREx-D6')")
    response = httpx.get(TAP, params={"LANG": "ADQL", "FORMAT": "csv", "QUERY": query}, timeout=900)
    response.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(response.text)))
    if rows and not {"obs_id", "s_region", "t_min"} <= set(rows[0]):
        raise ValueError("ObsCore did not return the requested columns")
    return rows


def corners(region):
    """The first four vertices of an ObsCore ``POLYGON ICRS ...`` footprint (the fifth closes it)."""
    values = [float(v) for v in region.split()[2:]]
    if len(values) < 8 or len(values) % 2:
        raise ValueError(f"Unexpected footprint: {region[:80]}")
    return values[:8]


def list_keys(prefix):
    keys, token = [], None
    with httpx.Client(timeout=60) as client:
        while True:
            params = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
            if token:
                params["continuation-token"] = token
            response = client.get(BUCKET, params=params)
            response.raise_for_status()
            root = ET.fromstring(response.text)
            keys += [k.text for k in root.iterfind("s3:Contents/s3:Key", NS)]
            if root.findtext("s3:IsTruncated", namespaces=NS) != "true":
                return keys
            token = root.findtext("s3:NextContinuationToken", namespaces=NS)


def load_keys(path):
    if not path.is_file():
        return {}
    with np.load(path, allow_pickle=False) as z:
        dirs = [str(x) for x in z["dirs"]]
        return {bytes(i): dirs[c] for i, c in zip(z["ids"], z["code"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="report what would be added without writing")
    args = parser.parse_args()

    base = pq.read_table(BASE_INDEX, columns=["obs_id", "det", "t_min"])
    update = pq.read_table(UPDATE_INDEX) if UPDATE_INDEX.is_file() else None
    after = max(float(pc.max(t["t_min"]).as_py()) for t in (base, update) if t is not None)
    with np.load(BASE_KEYS, allow_pickle=False) as z:
        base_ids = set(z["ids"].tolist())
    update_keys = load_keys(UPDATE_KEYS)
    indexed = set(zip(base["obs_id"].to_pylist(), base["det"].to_pylist()))
    if update is not None:
        indexed |= set(zip(update["obs_id"].to_pylist(), update["det"].to_pylist()))

    rows = obscore_rows(after)
    print(f"ObsCore: {len(rows)} D4–D6 exposures after MJD {after:.6f}")
    if not rows:
        return
    weeks = sorted({(r["obs_collection"].removeprefix("spherex_").split("_")[0], r["obs_id"].rsplit("_", 2)[0]) for r in rows})

    found = {}
    for release, week in weeks:
        for key in list_keys(f"{release}/level2/{week}/"):
            match = KEY.match(key)
            if match:
                # A retry directory reprocesses exposures that failed; prefer it when both exist.
                name = f"{match['obs']}D{match['det']}".encode()
                if name not in found or "_retry" in match["dir"]:
                    found[name] = match["dir"]
    print(f"S3: {len(found)} Level-2 files in {len(weeks)} week directories ({', '.join(w for _, w in weeks)})")

    added, skipped = defaultdict(list), defaultdict(int)
    for r in rows:
        det = int(r["energy_bandpassname"][-1])
        if (r["obs_id"], det) in indexed:
            skipped["already indexed"] += 1
            continue
        pair = [f"{r['obs_id']}D{d}".encode() for d in (det - 3, det)]
        if not all(p in found or p in base_ids or p in update_keys for p in pair):
            skipped["missing S3 key"] += 1
            continue
        added["obs_id"].append(r["obs_id"])
        added["coll"].append(r["obs_collection"].removeprefix("spherex_"))
        added["det"].append(det)
        added["t_min"].append(float(r["t_min"]))
        for i, value in enumerate(corners(r["s_region"])):
            added[f"c{i}"].append(value)
        indexed.add((r["obs_id"], det))

    new_keys = {k: v for k, v in found.items() if k not in base_ids and k not in update_keys}
    print(f"Rows: adding {len(added['obs_id'])}; skipped {dict(skipped)}. Keys: adding {len(new_keys)}")
    if args.dry_run or not added["obs_id"]:
        return

    previous = {name: update[name].to_pylist() for name in COLUMNS} if update is not None else {name: [] for name in COLUMNS}
    merged = {name: previous[name] + added[name] for name in COLUMNS}
    table = pa.table({
        "obs_id": pa.array(merged["obs_id"], pa.large_string()),
        "coll": pc.dictionary_encode(pa.array(merged["coll"], pa.string())).cast(pa.dictionary(pa.int8(), pa.string())),
        "det": pa.array(merged["det"], pa.int8()),
        "t_min": pa.array(merged["t_min"], pa.float64()),
        **{f"c{i}": pa.array(merged[f"c{i}"], pa.float32()) for i in range(8)},
    })
    pq.write_table(table, UPDATE_INDEX, compression="zstd")

    keys = {**update_keys, **new_keys}
    dirs = sorted(set(keys.values()))
    position = {d: i for i, d in enumerate(dirs)}
    names = sorted(keys)
    np.savez_compressed(UPDATE_KEYS, ids=np.array(names, dtype="S20"),
                        code=np.array([position[keys[n]] for n in names], dtype=np.int16), dirs=np.array(dirs))
    print(f"wrote {UPDATE_INDEX.relative_to(ROOT)} ({len(table)} rows) and {UPDATE_KEYS.relative_to(ROOT)} ({len(names)} keys)")


if __name__ == "__main__":
    main()
