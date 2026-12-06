"""Validate repository CITATION.cff metadata."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_citation_cff_has_author_affiliation_and_license():
    data = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert data["cff-version"] == "1.2.0"
    assert data["type"] == "software"
    assert data["license"] == "GPL-3.0"
    assert data["repository-code"] == "https://github.com/sebastianvelace/Breathing-Comets"
    assert data["url"] == "https://breathingcomets.org"
    author = data["authors"][0]
    assert author["given-names"] == "Sebastián"
    assert author["family-names"] == "Velandia Acevedo"
    assert author["affiliation"] == "Universidad Nacional de Colombia"
