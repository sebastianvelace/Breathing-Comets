"""Periodic comets need a unique Horizons record; the resolver must find one without guessing."""

import asyncio

import pytest
from spxcore import ephem, known


def test_candidates_for_periodic_and_non_periodic_comets():
    assert known.track_candidates({"des": "29P", "prefix": "P", "spkid": "1000079"}) == ["29P", "DES=29P; CAP", "1000079"]
    # a non-periodic comet keeps its plain designation first and adds no CAP form
    assert known.track_candidates({"des": "2025 N1", "prefix": "C", "spkid": "1004083"}) == ["2025 N1", "1004083"]
    assert known.track_candidates({"des": "2025 N1"}) == ["2025 N1"]
    # numbered asteroids append ';' so '1' (Ceres) does not match major body 1 (Mercury barycenter)
    assert known.track_candidates({"des": "1", "spkid": "2000001"}) == ["1;", "2000001"]


def test_first_resolving_identifier_wins(monkeypatch):
    seen = []

    def fake(designation, mjd):
        seen.append(designation)
        if designation != "DES=29P; CAP":
            raise ValueError("Horizons returned no ephemeris for this target and observer")
        return [[173.15, -2.74]]

    monkeypatch.setattr(ephem, "horizons_positions", fake)
    track, position = asyncio.run(known.first_working_track(["29P", "DES=29P; CAP", "1000079"], 61025.2))
    assert track == "DES=29P; CAP" and seen == ["29P", "DES=29P; CAP"] and position[0][0] == 173.15


def test_unavailable_service_is_not_swallowed(monkeypatch):
    def fake(designation, mjd):
        raise ephem.EphemerisUnavailable("Horizons is unavailable; retry later")

    monkeypatch.setattr(ephem, "horizons_positions", fake)
    with pytest.raises(ephem.EphemerisUnavailable):
        asyncio.run(known.first_working_track(["29P", "DES=29P; CAP"], 61025.2))


def test_all_unresolved_raises_a_clear_error(monkeypatch):
    def fake(designation, mjd):
        raise ValueError("no ephemeris")

    monkeypatch.setattr(ephem, "horizons_positions", fake)
    with pytest.raises(ValueError, match=r"no unique Horizons ephemeris \(tried 29P\)"):
        asyncio.run(known.first_working_track(["29P"], 61025.2))


def test_ambiguous_sbdb_answer_uses_only_an_exact_designation():
    matches = [{"pdes": "240P", "name": "240P/NEAT"}, {"pdes": "240P-B", "name": "240P/NEAT-B"}]
    assert known.pick_sbdb_match(matches, "240P") == "240P"
    assert known.pick_sbdb_match(matches, " 240p ") == "240P"
    with pytest.raises(ValueError, match="ambiguous: 240P/NEAT, 240P/NEAT-B"):
        known.pick_sbdb_match(matches, "240")
    with pytest.raises(ValueError, match="ambiguous"):
        known.pick_sbdb_match([{"pdes": "73P-B"}, {"pdes": "73P-C"}], "73P")


@pytest.mark.parametrize("query,expected_des,expected_name", [
    ("1P/Halley", "1P", "Halley"),
    (" 46P / Wirtanen ", "46P", "Wirtanen"),
    ("29P/Schwassmann-Wachmann", "29P", "Schwassmann-Wachmann"),
    ("240P-B/NEAT", "240P-B", "NEAT"),
    ("C/2025 N1 (ATLAS)", "C/2025 N1", "ATLAS"),
    ("C/2014 UN271 (Bernardinelli-Bernstein)", "C/2014 UN271", "Bernardinelli-Bernstein"),
    ("46P", "46P", None),
])
def test_normalize_moving_query_formats(query, expected_des, expected_name):
    assert known.normalize_moving_query(query) == (expected_des, expected_name)


def test_resolve_moving_handles_designation_and_name_variants(monkeypatch):
    seen = []

    class FakeResp:
        def __init__(self, code, payload):
            self.status_code, self._payload = code, payload

        def json(self):
            return self._payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    records = {
        "1P": {"object": {"des": "1P", "prefix": "P", "fullname": "1P/Halley"}},
        "46P": {"object": {"des": "46P", "prefix": "P", "fullname": "46P/Wirtanen"}},
        "C/2025 N1": {"object": {"des": "2025 N1", "prefix": "C", "fullname": "C/2025 N1 (ATLAS)"}},
    }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            q = (params or {}).get("sstr") or (params or {}).get("des")
            seen.append(q)
            if q in records:
                return FakeResp(200, records[q])
            return FakeResp(400, {})

    import numpy as np

    monkeypatch.setattr(known.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(ephem, "horizons_positions", lambda des, mjd: np.array([[180.0, 12.0]]))
    for q in ("1P/Halley", "46P/Wirtanen", "C/2025 N1 (ATLAS)"):
        out = asyncio.run(known.resolve(q))
        assert out["kind"] == "moving"
    assert seen == ["1P", "46P", "C/2025 N1"]
    assert known.pick_sbdb_match(
        [{"pdes": "2688", "name": "2688 Halley (1982 HG1)"}, {"pdes": "1P", "name": "1P/Halley"}],
        "1P/Halley",
    ) == "1P"
    with pytest.raises(ValueError, match="unresolved or ambiguous"):
        asyncio.run(known.resolve("1P/WrongComet"))
