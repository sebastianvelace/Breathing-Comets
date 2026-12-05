"""The comet atlas is a faithful, honest export of the retained research CSVs."""

import csv
import json
import math
import subprocess
import sys

import pytest
from spxcore.config import ROOT

SRC = ROOT / "data/derived/comets"
INDEX = ROOT / "apps/web/static/data/comets/index.json"


@pytest.fixture(scope="module")
def atlas():
    return json.loads(INDEX.read_text())


def csv_rows(name):
    with open(SRC / name, newline="", encoding="utf-8") as handle:
        return {r["name"]: r for r in csv.DictReader(handle)}


def test_every_census_comet_is_exported_once(atlas):
    census = csv_rows("co2_census_physical.csv")
    assert {c["name"] for c in atlas["comets"]} == set(census)
    assert len({c["slug"] for c in atlas["comets"]}) == len(census) == atlas["counts"]["comets"]


def test_numbers_are_copied_from_the_csv(atlas):
    census = csv_rows("co2_census_physical.csv")
    for comet in atlas["comets"]:
        row = census[comet["name"]]
        assert comet["co2"]["q50"] == float(row["QA_50"])
        assert comet["co2"]["q16"] == float(row["QA_16"])
        assert comet["co2"]["q84"] == float(row["QA_84"])
        assert comet["co2"]["snr_det"] == float(row["snr_detect"])
        assert comet["co2"]["chi2_red"] == float(row["chi2_phys"])
        assert comet["r_au"] == float(row["r_au"])
        assert comet["co2"]["q16"] < comet["co2"]["q50"] < comet["co2"]["q84"]


def test_status_rule_and_honesty_flags(atlas):
    by = {c["name"]: c for c in atlas["comets"]}
    expected_counts = {"detected": 0, "with_systematics": 0, "marginal": 0, "not_detected": 0}
    for comet in atlas["comets"]:
        snr_phys = comet["co2"]["snr_phys"]
        core = comet["co2"]["n_core"]
        chi2 = comet["co2"]["chi2_red"]
        r_au = comet["r_au"]
        if snr_phys < 3:
            expected = "not_detected"
        elif core == 0:
            expected = "marginal"
        elif chi2 >= 50 or r_au > 10:
            expected = "with_systematics"
        elif snr_phys < 5:
            expected = "marginal"
        else:
            expected = "detected"
        assert comet["co2"]["status"] == expected
        expected_counts[expected] += 1
        if expected == "not_detected":
            assert comet["co2"]["q_upper_3sigma"] == pytest.approx(3.0 * comet["co2"]["q50"] / snr_phys)
        else:
            assert comet["co2"]["q_upper_3sigma"] is None
    assert expected_counts == {"detected": 14, "with_systematics": 3, "marginal": 2, "not_detected": 1}
    assert atlas["counts"] == {"comets": 20, **expected_counts}
    assert by["235P/LINEAR"]["co2"]["status"] == "not_detected"
    assert by["235P/LINEAR"]["co2"]["q_upper_3sigma"] == pytest.approx(1.78e26, rel=1e-2)
    assert by["C/2025 Q3 (ATLAS)"]["co2"]["status"] == "marginal"
    assert by["C/2014 UN271 (Bernardinelli-Bernstein)"]["co2"]["status"] == "with_systematics"
    assert by["P/2021 N1 (ZTF)"]["co2"]["status"] == "marginal"
    assert by["3I/ATLAS"]["co2"]["status"] == "with_systematics"  # chi2 ~ 202
    assert by["C/2025 A6 (Lemmon)"]["co2"]["status"] == "with_systematics"  # chi2 ~ 80
    assert by["C/2022 N2 (PANSTARRS)"]["co2"]["snr_det"] > 60
    assert "far_unreliable" in by["C/2014 UN271 (Bernardinelli-Bernstein)"]["flags"]
    assert "zero_core" in by["235P/LINEAR"]["flags"] and "zero_core" in by["C/2025 Q3 (ATLAS)"]["flags"]


def test_velocity_systematic_is_about_forty_percent(atlas):
    values = [c["co2"]["sys_v"] for c in atlas["comets"]]
    assert all(0.55 < v < 0.65 for v in values)


def test_validation_rows_carry_sources_and_measured_values(atlas):
    rows = {v["id"]: v for v in atlas["validation"]}
    aug = rows["3i-atlas_co2_2025-08"]
    prelim = rows["3i-atlas_co2_2025-08_prelim"]
    assert aug["measured"] == pytest.approx(1.17e27) and aug["chi2_red"] < 50
    assert aug["status"] == "tension"
    assert aug["measured"] < aug["published_lo"]
    assert aug["g_factor_effect_pct"] == pytest.approx(9.1, abs=0.2)
    assert "2512.07318" in aug["source"]
    assert prelim["status"] == "preliminary"
    assert "2508.15469" in prelim["source"]
    co = csv_rows("co_census_final.csv")["29P/Schwassmann-Wachmann"]
    p29 = rows["29p_co_2025-12"]
    assert p29["measured"] == float(co["QCO_50"])
    assert p29["status"] == "caveated" and p29["over_chi2_threshold"] is True
    assert p29["simultaneous"] is False
    p29_jwst_co2 = rows["29p_co2_2025-12_faggi2024"]
    assert "10.1038/s41550-024-02319-3" in p29_jwst_co2["source"]
    assert p29_jwst_co2["published_lo"] == p29_jwst_co2["published_hi"] == pytest.approx(6.4e26)
    assert "combined uncertainty not reported" in p29_jwst_co2["source"]
    assert p29_jwst_co2["simultaneous"] is False
    assert {p["id"] for p in atlas["pending"]} == {"3i-atlas_h2o_2025-08"}


def test_no_non_finite_numbers(atlas):
    def walk(x):
        if isinstance(x, float):
            assert math.isfinite(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(atlas)


def test_export_is_reproducible(atlas, tmp_path):
    before = json.loads(INDEX.read_text())
    subprocess.run([sys.executable, str(ROOT / "pipelines/export_comets.py"), str(tmp_path / "index.json")], check=True, capture_output=True)
    after = json.loads((tmp_path / "index.json").read_text())
    before.pop("generated"), after.pop("generated")
    assert before == after
