"""Measure API latency on random sky fields: cold and repeated stacks, and live spectra.

Fields are drawn uniformly on the sphere with a fixed seed, so a rerun asks for the same
positions. A rerun is therefore warm unless --seed changes: use a new seed for a cold sample.

Usage:
    uv run python experiments/bench_latency.py --fields 30 --spectra 6 --seed 20261205 \
        --out docs/verification/latency-2026-12-05.json
"""

import argparse
import json
import statistics
import time
from datetime import UTC, datetime

import httpx
import numpy as np


def random_fields(n, seed):
    rng = np.random.default_rng(seed)
    ra = rng.uniform(0, 360, n)
    dec = np.rad2deg(np.arcsin(rng.uniform(-1, 1, n)))
    return [(round(float(r), 5), round(float(d), 5)) for r, d in zip(ra, dec)]


def timed(client, url, params):
    """One request, timed to the end of the body. The API allows 30 image or spectrum requests per
    minute per address; a 429 is waited out (not timed) and the request is repeated."""
    for _ in range(5):
        start = time.perf_counter()
        try:
            response = client.get(url, params=params)
        except httpx.HTTPError as exc:
            return {"s": round(time.perf_counter() - start, 3), "status": 0, "error": type(exc).__name__, "bytes": 0, "body": b""}
        elapsed = round(time.perf_counter() - start, 3)
        if response.status_code != 429:
            break
        time.sleep(int(response.headers.get("Retry-After", "30")) + 1)
    body, code = response.content, response.status_code
    error = response.json()["error"]["code"] if code >= 400 and body[:1] == b"{" else None
    return {"s": elapsed, "status": code, "error": error, "bytes": len(body), "body": body}


def summary(values):
    if not values:
        return None
    ordered = sorted(values)

    def pick(q):
        return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]
    return {"n": len(values), "p50": pick(.5), "p95": pick(.95), "max": ordered[-1], "mean": round(statistics.fmean(values), 3)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="https://api.breathingcomets.org/v1")
    parser.add_argument("--fields", type=int, default=30)
    parser.add_argument("--spectra", type=int, default=6)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--det", type=int, default=4)
    parser.add_argument("--out")
    args = parser.parse_args()
    fields = random_fields(args.fields, args.seed)
    stacks, spectra = [], []
    with httpx.Client(timeout=120) as client:
        for ra, dec in fields:
            params = {"ra": ra, "dec": dec, "det": args.det, "max_frames": 20}
            cold = timed(client, f"{args.api}/stack", params)
            warm = timed(client, f"{args.api}/stack", params)
            stacks.append({"ra": ra, "dec": dec, "cold": {k: v for k, v in cold.items() if k != "body"},
                           "warm": {k: v for k, v in warm.items() if k != "body"}})
            print(f"stack {ra:9.4f} {dec:+8.4f}  cold {cold['s']:6.2f}s {cold['status']}  warm {warm['s']:5.2f}s", flush=True)
        for ra, dec in fields[:args.spectra]:
            runs = []
            for _ in range(2):
                result = timed(client, f"{args.api}/spectrum", {"ra": ra, "dec": dec})
                lines = [json.loads(line) for line in result.pop("body").splitlines() if line.strip()]
                done = next((x for x in lines if x.get("type") == "complete"), {})
                result.update(points=done.get("points"), rejected=done.get("rejected"),
                              saturated=sum(bool(x.get("sat")) for x in lines),
                              gaia_warning=any(x.get("source") == "gaia" for x in lines if x.get("type") == "warning"))
                runs.append(result)
            spectra.append({"ra": ra, "dec": dec, "first": runs[0], "repeat": runs[1]})
            print(f"spectrum {ra:9.4f} {dec:+8.4f}  first {runs[0]['s']:6.2f}s  repeat {runs[1]['s']:6.2f}s  "
                  f"points {runs[0]['points']} rejected {runs[0]['rejected']}", flush=True)

    ok = [s for s in stacks if s["cold"]["status"] == 200]
    report = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"), "api": args.api, "seed": args.seed,
        "detector": args.det, "fields": len(fields),
        "stack_cold_s": summary([s["cold"]["s"] for s in ok]),
        "stack_warm_s": summary([s["warm"]["s"] for s in ok]),
        "stack_outcomes": {str(k): sum(1 for s in stacks if (s["cold"]["error"] or s["cold"]["status"]) == k)
                           for k in {s["cold"]["error"] or s["cold"]["status"] for s in stacks}},
        "spectrum_first_s": summary([s["first"]["s"] for s in spectra if s["first"]["status"] == 200]),
        "spectrum_repeat_s": summary([s["repeat"]["s"] for s in spectra if s["repeat"]["status"] == 200]),
        "stacks": stacks, "spectra": spectra,
    }
    text = json.dumps(report, indent=1)
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(text + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in ("stacks", "spectra")}, indent=1))


if __name__ == "__main__":
    main()
