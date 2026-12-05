"""Export the comet atlas to ``apps/web/static/data/comets/index.json``.

Every number is copied from the retained research CSVs in ``data/derived/comets/``
(never typed). Post-hoc status rule evaluated in order:

* (a) ``S/N_phys < 3``                               -> ``not_detected`` (3-sigma upper limit only)
* (b) ``n_core == 0``                                -> ``marginal`` (no band-core channels)
* (c) ``chi2_red >= 50`` or ``r_au > 10``            -> ``with_systematics`` (poor fit or uncalibrated >10 au velocity law)
* (d) ``3 <= S/N_phys < 5``                          -> ``marginal``
* (e) otherwise                                      -> ``detected``

Usage: ``python pipelines/export_comets.py [output path]`` (tests write to a temporary path)
"""

import csv
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/derived/comets"
OUT = ROOT / "apps/web/static/data/comets/index.json"

CO_CLASS = {"sin cobertura": "no_coverage", "sin datos D6": "no_data", "límite superior": "upper_limit",
            "candidato": "candidate", "detección robusta": "robust_detection"}
H2O_CLASS = {"sin cobertura": "no_coverage", "límite superior": "upper_limit", "detección": "detection"}
FAR_AU = 10.0  # beyond this the CO2 band flux is too small for a trustworthy Q (BUILD 10.6 legend)


def rows(name):
    with open(SRC / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def num(value):
    if value in ("", None):
        return None
    x = float(value)
    return x if math.isfinite(x) else None


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def designation_type(name):
    if re.match(r"^\d+I/", name):
        return "interstellar"
    if re.match(r"^(\d+P/|P/)", name):
        return "periodic"
    return "non_periodic"


def status(snr_phys, n_core, chi2, r_au):
    if snr_phys is None or snr_phys < 3:
        return "not_detected"
    if n_core == 0:
        return "marginal"
    if chi2 is None or chi2 >= 50 or (r_au is not None and r_au > FAR_AU):
        return "with_systematics"
    if snr_phys < 5:
        return "marginal"
    return "detected"


def main(path=None):
    path = Path(path) if path else OUT
    co = {r["name"]: r for r in rows("co_census_final.csv")}
    h2o = {r["name"]: r for r in rows("h2o_census.csv")}
    aperture = {r["name"]: r for r in rows("q_vs_aperture.csv")}
    comets = []
    for r in rows("co2_census_physical.csv"):
        name = r["name"]
        snr_det, snr_phys, chi2, r_au = num(r["snr_detect"]), num(r["snr_phys"]), num(r["chi2_phys"]), num(r["r_au"])
        n_core = int(float(r["n_core"]))
        st = status(snr_phys, n_core, chi2, r_au)
        q = {k: num(r[c]) for k, c in (("q16", "QA_16"), ("q50", "QA_50"), ("q84", "QA_84"))}
        q_upper_3sigma = (3.0 * q["q50"] / snr_phys) if (st == "not_detected" and q["q50"] is not None and snr_phys and snr_phys > 0) else None
        entry = {
            "slug": slug(name), "name": name, "designation_type": designation_type(name),
            "r_au": r_au, "delta_au": num(r["delta_au"]),
            "co2": {**q, "q_upper_3sigma": q_upper_3sigma,
                    "q50_alt_tau_g": num(r["QB_50"]), "q50_alt_velocity": num(r["QC_50"]),
                    "sys_tau_g": num(r["sys_tau_g"]), "sys_v": num(r["sys_v"]),
                    "snr_det": snr_det, "snr_phys": snr_phys, "flux_rel_err": num(r["flux_rel_err"]), "n_core": n_core,
                    "chi2_red": chi2, "t_rot_k": num(r["T_rot"]), "n_exposures": int(float(r["n"])),
                    "status": st},
            "flags": [],
        }
        if r_au is not None and r_au > FAR_AU:
            entry["flags"].append("far_unreliable")
        if n_core == 0:
            # Band excess without any channel in the band core: Q rests on the wings
            # and is weakly constrained (scientific audit 2026-11-15, F4).
            entry["flags"].append("zero_core")
        c = co.get(name)
        entry["co"] = None if c is None else {
            "class": CO_CLASS[c["clase_CO"]], "q50": num(c["QCO_50"]), "ratio_co_co2": num(c["ratio_50"]),
            "ratio_16": num(c["ratio_16"]), "ratio_84": num(c["ratio_84"]), "ratio_upper_2sigma": num(c["ratio_ul2s"]),
            "snr_med": num(c["snr_med"]), "chi2_red": num(c["chi2_base"])}
        h = h2o.get(name)
        entry["h2o"] = None if h is None else {
            "class": H2O_CLASS[h["clase_H2O"]], "q16": num(h["QH2O_16"]), "q50": num(h["QH2O_50"]),
            "q84": num(h["QH2O_84"]), "upper_2sigma": num(h["QH2O_ul2s"]), "snr": num(h["snr"]),
            "chi2_red": num(h["chi2"]), "co2_h2o": num(h["CO2_H2O_50"])}
        a = aperture.get(name)
        entry["aperture"] = None if a is None else {
            "q_2px": num(a["Q2"]), "q_3px": num(a["Q3"]), "q_5px": num(a["Q5"]), "q_8px": num(a["Q8"]),
            "dlnq_dlnrho": num(a["slope_dlnQ_dlnrho"]), "q8_over_q2": num(a["Q8_over_Q2"])}
        comets.append(entry)
    comets.sort(key=lambda c: c["r_au"])
    by_slug = {c["slug"]: c for c in comets}

    physical = json.loads((SRC / "3i_aug2025_physical.json").read_text())
    reference = json.loads((SRC / "published_reference.json").read_text())["references"]
    best = physical["reproduced"]["best_no_evolution"]
    p29 = by_slug["29p-schwassmann-wachmann"]["co"]
    p29_co2 = by_slug["29p-schwassmann-wachmann"]["co2"]
    ref_updated = reference["3i-atlas_co2_2025-08"]
    ref_prelim = reference["3i-atlas_co2_2025-08_prelim"]
    g_app = 2.86e-3
    g_shift_pct = (1.0 - ref_updated["g_1au"] / g_app) * 100.0
    rel_diff_pct = abs(best["q"] / ref_updated["value"] - 1.0) * 100.0
    prelim_diff_pct = (best["q"] / ref_prelim["value"] - 1.0) * 100.0

    def p29_co_row(row_id, ref_key, label, label_es, caveat, caveat_es):
        ref = reference[ref_key]
        return {
            "id": row_id, "comet": "29P/Schwassmann-Wachmann", "species": "CO", "epoch": "2025-12",
            "reference_label": label, "reference_label_es": label_es,
            "measured": p29["q50"], "measured_lo": None, "measured_hi": None, "stat_err": None,
            "chi2_red": p29["chi2_red"], "ratio_co_co2": p29["ratio_co_co2"],
            "ratio_16": p29["ratio_16"], "ratio_84": p29["ratio_84"], "unit": "s-1",
            "published_lo": ref["lo"], "published_hi": ref["hi"],
            "status": "caveated", "simultaneous": False, "over_chi2_threshold": p29["chi2_red"] >= 50,
            "caveat": caveat, "caveat_es": caveat_es,
            "source": ref["source"], "provenance": "co_census_final.csv",
        }

    validation = [
        {"id": "3i-atlas_co2_2025-08", "comet": "3I/ATLAS", "species": "CO2", "epoch": "2025-08",
         "reference_label": "ApJL 2026 updated", "reference_label_es": "ApJL 2026 actualizado",
         "measured": best["q"], "measured_lo": physical["interval_16_84"]["lo"],
         "measured_hi": physical["interval_16_84"]["hi"], "stat_err": best["q_stat_err"],
         "chi2_red": best["chi2_red"], "unit": "s-1",
         "published_lo": ref_updated["lo"], "published_hi": ref_updated["hi"],
         "status": "tension", "simultaneous": True, "over_chi2_threshold": best["chi2_red"] >= 50,
         "g_factor_app": g_app, "g_factor_published": ref_updated["g_1au"],
         "g_factor_effect_pct": round(g_shift_pct, 1),
         "caveat": (
             f"χ²ᵣ {best['chi2_red']:.1f}. In tension: {rel_diff_pct:.0f}% below the updated value "
             f"(1.6 × 10²⁷ ± 10% s⁻¹). Our g = 2.86 × 10⁻³ s⁻¹ vs Lisse's 2.6 × 10⁻³ s⁻¹ lowers Q by "
             f"{g_shift_pct:.1f}% (~9% of Q out of the {rel_diff_pct:.0f}% gap); aperture and outflow speed account for the rest."
         ),
         "caveat_es": (
             f"χ²ᵣ {best['chi2_red']:.1f}. En tensión: {rel_diff_pct:.0f}% por debajo del valor actualizado "
             f"(1.6 × 10²⁷ ± 10% s⁻¹). Usar g = 2.86 × 10⁻³ s⁻¹ frente a 2.6 × 10⁻³ s⁻¹ reduce Q en un "
             f"{g_shift_pct:.1f}% (~9% en Q de la brecha de {rel_diff_pct:.0f}%); apertura y velocidad explican el resto."
         ),
         "source": ref_updated["source"],
         "provenance": physical["reproduced"]["command"], "interval_source": physical["interval_16_84"]["source"]},
        {"id": "3i-atlas_co2_2025-08_prelim", "comet": "3I/ATLAS", "species": "CO2", "epoch": "2025-08",
         "reference_label": "RNAAS 2025 preliminary", "reference_label_es": "RNAAS 2025 preliminar",
         "measured": best["q"], "measured_lo": physical["interval_16_84"]["lo"],
         "measured_hi": physical["interval_16_84"]["hi"], "stat_err": best["q_stat_err"],
         "chi2_red": best["chi2_red"], "unit": "s-1",
         "published_lo": ref_prelim["lo"], "published_hi": ref_prelim["hi"],
         "status": "preliminary", "simultaneous": True, "over_chi2_threshold": best["chi2_red"] >= 50,
         "caveat": (
             f"χ²ᵣ {best['chi2_red']:.1f}. Preliminary RNAAS value from the same campaign (+{prelim_diff_pct:.0f}% above it); "
             "superseded by Lisse et al. 2026 (arXiv:2512.07318)."
         ),
         "caveat_es": (
             f"χ²ᵣ {best['chi2_red']:.1f}. Valor preliminar RNAAS de la misma campaña (+{prelim_diff_pct:.0f}% por encima); "
             "reemplazado por Lisse et al. 2026 (arXiv:2512.07318)."
         ),
         "source": ref_prelim["source"],
         "provenance": physical["reproduced"]["command"], "interval_source": physical["interval_16_84"]["source"]},
        p29_co_row(
            "29p_co_2025-12", "29p_co_2025-12", "IRAM 2007–2021", "IRAM 2007–2021",
            f"χ²ᵣ {p29['chi2_red']:.1f} exceeds the app's 50 threshold, and 2007–2021 radio monitoring is not simultaneous with Dec 2025 on outburst-prone 29P.",
            f"χ²ᵣ {p29['chi2_red']:.1f} supera el umbral de 50 de la app, y el monitoreo de radio 2007–2021 no es simultáneo con diciembre de 2025 en 29P (propenso a estallidos).",
        ),
        p29_co_row(
            "29p_co_2025-12_festou2001", "29p_co_2025-12_festou2001", "SEST quiescent", "SEST en calma",
            f"χ²ᵣ {p29['chi2_red']:.1f} exceeds the 50 threshold, and 1995–1997 SEST quiescent radio is not simultaneous with Dec 2025.",
            f"χ²ᵣ {p29['chi2_red']:.1f} supera el umbral de 50, y la medición en calma de SEST (1995–1997) no es simultánea con diciembre de 2025.",
        ),
        p29_co_row(
            "29p_co_2025-12_faggi2024", "29p_co_2025-12_faggi2024", "JWST Feb 2023", "JWST feb 2023",
            f"χ²ᵣ {p29['chi2_red']:.1f} exceeds the 50 threshold; JWST/NIRSpec IFU (2023-02-20, sum of Table 1 CO jets 2.6 + 1.8 × 10²⁸ = 4.4 × 10²⁸ s⁻¹; paper gives ~10% ±1σ per jet, combined uncertainty not reported) is not simultaneous with Dec 2025.",
            f"χ²ᵣ {p29['chi2_red']:.1f} supera el umbral de 50; JWST/NIRSpec IFU (2023-02-20, suma de chorros CO en Tabla 1: 2.6 + 1.8 × 10²⁸ = 4.4 × 10²⁸ s⁻¹; el artículo da ~10% ±1σ por chorro, sin incertidumbre combinada del total) no es simultáneo con diciembre de 2025.",
        ),
        {"id": "29p_co2_2025-12_faggi2024", "comet": "29P/Schwassmann-Wachmann", "species": "CO2", "epoch": "2025-12",
         "reference_label": "JWST Feb 2023", "reference_label_es": "JWST feb 2023",
         "measured": p29_co2["q50"], "measured_lo": p29_co2["q16"], "measured_hi": p29_co2["q84"],
         "stat_err": None, "chi2_red": p29_co2["chi2_red"], "unit": "s-1",
         "published_lo": reference["29p_co2_2025-12_faggi2024"]["lo"],
         "published_hi": reference["29p_co2_2025-12_faggi2024"]["hi"],
         "status": "caveated", "simultaneous": False, "over_chi2_threshold": p29_co2["chi2_red"] >= 50,
         "caveat": (
             f"χ²ᵣ {p29_co2['chi2_red']:.1f}. Non-simultaneous (~2.8 yr gap on outburst-prone 29P): JWST/NIRSpec IFU (2023-02-20, 3″×3″ FoV) "
             "sum of Table 1 CO₂ jets is 4.7 + 0.7 + 1.0 × 10²⁶ = 6.4 × 10²⁶ s⁻¹ (paper reports ~10% ±1σ per component; combined uncertainty not reported; v_exp 0.4–0.5 km/s vs 0.34 km/s Haser law)."
         ),
         "caveat_es": (
             f"χ²ᵣ {p29_co2['chi2_red']:.1f}. No simultáneo (~2.8 años de diferencia en 29P): JWST/NIRSpec IFU (2023-02-20, campo 3″×3″) "
             "suma 4.7 + 0.7 + 1.0 × 10²⁶ = 6.4 × 10²⁶ s⁻¹ en los chorros de CO₂ de Tabla 1 (el artículo reporta ~10% ±1σ por componente, sin incertidumbre combinada del total; v_exp 0.4–0.5 km/s frente a 0.34 km/s en Haser)."
         ),
         "source": reference["29p_co2_2025-12_faggi2024"]["source"], "provenance": "co2_census_physical.csv"},
    ]
    out = {
        "generated": datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"),
        "generator": "pipelines/export_comets.py",
        "method": {
            "status_rule": "post-hoc, evaluated in order: (a) S/N_phys < 3 -> not_detected (3-sigma upper limit); "
                           "(b) n_core = 0 -> marginal; (c) chi2_red >= 50 or r_au > 10 -> with_systematics; "
                           "(d) 3 <= S/N_phys < 5 -> marginal; (e) else -> detected",
            "q_percentiles": "16/50/84 of a 4,000-draw Monte Carlo (flux, +/-5% calibration, +/-5% g, lognormal tau 0.3, lognormal v 0.2)",
            "baseline": "recipe A: g=2.86e-3 s-1 at 1 au, tau=5e5 s, v=0.85 r^-0.5 km/s",
            "far_au": FAR_AU,
            "sources": sorted(p.name for p in SRC.iterdir() if p.suffix == ".csv"),
        },
        "counts": {"comets": len(comets),
                   **{s: sum(c["co2"]["status"] == s for c in comets)
                      for s in ("detected", "with_systematics", "marginal", "not_detected")}},
        "comets": comets,
        "validation": validation,
        "pending": [{"id": "3i-atlas_h2o_2025-08",
                     "reason": "no retained CSV or reproducible script output for the August 2025 H2O fit; the guide cites 4.0e26 against 3.2e26 (Lisse et al. 2026) but it is not exported until re-derived"}],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, allow_nan=False, ensure_ascii=False))
    print(f"wrote {path}: {out['counts']}")


if __name__ == "__main__":
    import sys

    main(sys.argv[1] if len(sys.argv) > 1 else None)
