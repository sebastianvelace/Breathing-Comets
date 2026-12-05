"""API boundaries: real canonical keys, error envelopes, CORS and resource limits."""

import pytest
from fastapi.testclient import TestClient

from services.api.app.main import RATE_LIMITS, app


@pytest.fixture
def client():
    RATE_LIMITS.clear()
    with TestClient(app) as instance:
        yield instance
    RATE_LIMITS.clear()


@pytest.mark.parametrize("path", ["/v1/stack?ra=nan&dec=0", "/v1/gaia?ra=0&dec=0&radius=2", "/v1/spectrum?ra=1&dec=-91", "/v1/exposures?ra=1&dec=1&det=7", "/v1/known?ra=1&dec=1&fov=.2&mjd=NaN", "/missing"])
def test_errors_are_versioned_json(client, path):
    response = client.get(path)
    assert response.status_code in (404, 422)
    assert set(response.json()["error"]) == {"code", "source", "message", "retry_after_s"}
    assert "X-SPX-Data-Version" in response.headers


def test_rate_limit_shared_across_stack_and_spectrum(client):
    for i in range(30):
        response = client.get("/v1/stack" if i % 2 else "/v1/spectrum")
        assert response.status_code == 422
    response = client.get("/v1/spectrum")
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert client.get("/v1/health").status_code == 200


@pytest.mark.parametrize("origin", ["https://breathingcomets.org", "https://breathing-comets.pages.dev", "https://abcd1234.breathing-comets.pages.dev"])
def test_cors_permits_production_and_preview(client, origin):
    response = client.get("/v1/health", headers={"Origin": origin})
    assert response.headers["access-control-allow-origin"] == origin


def test_fits_redirect_uses_index_and_public_bucket(client):
    response = client.get("/v1/fits", params={"obs_id": "2026W19_2A_1286_1", "det": 4, "collection": "qr2"}, follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "https://nasa-irsa-spherex.s3.us-east-1.amazonaws.com/dr1/level2/2026W19_2A/l2b-v27-2026-245/4/level2_2026W19_2A_1286_1D4_spx_l2b-v27-2026-245.fits"


def test_declared_spectrum_has_no_aperture_parameter(client):
    schema = client.get("/openapi.json").json()
    parameters = schema["paths"]["/v1/spectrum"]["get"]["parameters"]
    assert {p["name"] for p in parameters} == {"ra", "dec", "t0", "t1", "track"}


@pytest.mark.parametrize("transient, cached", [(False, True), (True, False)])
def test_spectrum_cache_keeps_deterministic_rejections_only(client, monkeypatch, tmp_path, transient, cached):
    from services.api.app import main, science

    monkeypatch.setattr(science, "CACHE_DIR", tmp_path)
    rows = [{"obs_id": f"o{i}", "det": 1, "mjd": 61000.0 + i, "visit": i, "collection": "dr1"} for i in range(2)]
    monkeypatch.setattr(main.get_index(), "query", lambda *a: rows)

    async def no_neighbors(*a):
        return []

    async def no_motion(*a):
        return None

    async def fake_stream(selected, *a, **k):
        yield {"obs_id": "o0", "det": 1, "lam_um": 1.0, "flux_mjy": 1.0, "err_mjy": 0.1}
        yield {"obs_id": "o1", "det": 1, "error": {"code": "MEASUREMENT_UNAVAILABLE",
                                                     "message": "edge", "transient": transient}}
    monkeypatch.setattr(science, "catalog", no_neighbors)
    monkeypatch.setattr(science, "point_motion", no_motion)
    monkeypatch.setattr(main.spectrum, "stream_spectrum", fake_stream)
    assert client.get("/v1/spectrum?ra=10&dec=10").status_code == 200
    assert any((tmp_path / "api" / "spectrum").glob("*.ndjson")) is cached


def test_spectrum_cache_key_includes_index_and_calibration_versions(client, monkeypatch, tmp_path):
    from services.api.app import main, science

    monkeypatch.setattr(science, "CACHE_DIR", tmp_path)
    rows = [{"obs_id": "o0", "det": 1, "mjd": 61000.0, "visit": 0, "collection": "dr1"}]
    index = main.get_index()
    monkeypatch.setattr(index, "query", lambda *a: rows)
    monkeypatch.setattr(science, "catalog", lambda *a: _coro([]))
    monkeypatch.setattr(science, "point_motion", lambda *a: _coro(None))
    calls = 0

    async def fake_stream(selected, *a, **k):
        nonlocal calls
        calls += 1
        yield {"obs_id": "o0", "det": 1, "lam_um": 1.0, "flux_mjy": float(calls), "err_mjy": 0.1}

    monkeypatch.setattr(main.spectrum, "stream_spectrum", fake_stream)
    assert client.get("/v1/spectrum?ra=10&dec=10").status_code == 200
    assert client.get("/v1/spectrum?ra=10&dec=10").status_code == 200
    assert calls == 1

    monkeypatch.setattr(index, "version", "999999:62000.000000")
    assert client.get("/v1/spectrum?ra=10&dec=10").status_code == 200
    assert calls == 2

    monkeypatch.setattr(main.calib, "SWCS", "cal-swcs-v6-test")
    assert client.get("/v1/spectrum?ra=10&dec=10").status_code == 200
    assert calls == 3


async def _coro(value):
    return value


def _match_dockerignore(rel_path, rules):
    import re

    def matches(pattern, path):
        pattern = pattern.rstrip("/")
        if "**" in pattern:
            regex = "^" + re.escape(pattern).replace(r"\*\*", ".*").replace(r"\*", "[^/]*") + "(?:/.*)?$"
            return bool(re.match(regex, path))
        regex = "^" + re.escape(pattern).replace(r"\*", "[^/]*") + "(?:/.*)?$"
        return bool(re.match(regex, path))

    ignored = False
    for raw in rules:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        pat = line[1:] if negated else line
        if matches(pat, rel_path):
            ignored = not negated
    return ignored


def test_dockerignore_keeps_api_inputs_and_excludes_bloat():
    from spxcore.config import ROOT

    rules = (ROOT / ".dockerignore").read_text().splitlines()
    for line in (ROOT / "services/api/Dockerfile").read_text().splitlines():
        if line.startswith("COPY "):
            for src in line.split()[1:-1]:
                target = ROOT / src
                assert target.exists(), f"Missing Dockerfile COPY source: {src}"
                assert not _match_dockerignore(src, rules), f"{src} is ignored by .dockerignore"
                if target.is_dir():
                    sample = next(p for p in target.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
                    rel = sample.relative_to(ROOT).as_posix()
                    assert not _match_dockerignore(rel, rules), f"{rel} inside {src} is ignored by .dockerignore"
    for excluded in ("video/film/shot.mp4", "apps/web/src/routes/+page.svelte", "apps/web/node_modules/svelte/package.json", "apps/web/build/index.html", "data/cache/test.json", "docs/BUILD.md"):
        assert _match_dockerignore(excluded, rules), f"{excluded} should be excluded by .dockerignore"
    assert '"--no-access-log"' in (ROOT / "services/api/Dockerfile").read_text()


def test_track_windows_splits_coverage_into_at_most_45_day_intervals(monkeypatch, tmp_path):
    import numpy as np
    from fastapi.testclient import TestClient
    from services.api.app import main, science
    from spxcore import ephem

    monkeypatch.setattr(science, "CACHE_DIR", tmp_path)
    fake_rows = {
        60800.0: [{"obs_id": "A1", "det": 4}, {"obs_id": "A2", "det": 5}],
        60810.0: [{"obs_id": "A3", "det": 4}],
        60870.0: [{"obs_id": "B1", "det": 6}],
    }

    class FakeTable:
        def __getitem__(self, col):
            assert col == "t_min"
            import pyarrow as pa
            return pa.array([60800.0, 60870.0])

    class FakeIndex:
        version = "test:60870"
        table = FakeTable()

        def query(self, ra, dec, det, t0, t1):
            out = []
            for mjd, rows in fake_rows.items():
                if t0 <= mjd <= t1:
                    out.extend(rows)
            return out

    monkeypatch.setattr(science, "get_index", lambda: FakeIndex())
    monkeypatch.setattr(ephem, "horizons_positions", lambda track, mjds: np.column_stack((np.full(len(mjds), 150.0), np.full(len(mjds), 12.0))))
    client = TestClient(main.app)
    res = client.get("/v1/track-windows", params={"track": "DES=29P; CAP"})
    assert res.status_code == 200
    body = res.json()
    assert len(body["windows"]) == 2
    assert all(w["t1"] - w["t0"] <= 45.0 for w in body["windows"])
    assert body["windows"][0]["detectors"] == [4, 5]
    assert body["windows"][0]["exposures"] == 3
    assert body["windows"][1]["detectors"] == [6]
