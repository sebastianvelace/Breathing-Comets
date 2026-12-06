"""Verify ``pipelines.reproduce`` regenerates public products and flags only volatile metadata diffs."""

import pipelines.reproduce as reproduce


def test_reproduce_public_pipelines_match_content_and_declare_private_gaps():
    report = reproduce.verify(restore=True)

    assert report["counts"]["content_diff"] == 0, [
        f for f in report["files"] if f["status"] == "content_diff"
    ]
    assert report["counts"]["byte_identical"] >= 2
    by_path = {f["path"]: f for f in report["files"]}
    assert by_path["apps/web/src/lib/data/channels-lite.json"]["status"] == "byte_identical"
    assert by_path["apps/web/static/data/neo/validation_diameters.json"]["status"] == "byte_identical"

    missing_scripts = {item["script"] for item in report["missing_private_generators"]}
    assert "research/11_band_physical.py" in missing_scripts
    assert "research/13_census_physical.py" in missing_scripts
    assert "research/feasibility/neatm.py" in missing_scripts
