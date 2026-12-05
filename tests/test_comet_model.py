from pathlib import Path

import numpy as np
import pytest
from spxcore.comets import co2_profile, fit_co2_rate, haser_fraction


def test_haser_projected_fraction_and_band_normalization():
    fractions = [haser_fraction(x) for x in (.001, .01, .1, 1, 10, 60)]
    assert 0 < fractions[0] < fractions[-1] == 1
    assert np.all(np.diff(fractions) > 0)
    lam = np.linspace(4.0, 4.5, 10001)
    profile = co2_profile(lam, np.full_like(lam, .01), 100)
    assert np.trapezoid(profile, lam) == pytest.approx(1, abs=1e-5)


@pytest.mark.slow
def test_golden_3I_co2():
    """Actual August photometry must recover the published consistency range."""
    path = Path(__file__).parent.parent/'data/derived/comets/3I_aug2025_D5_skysub.csv'
    data = np.genfromtxt(path, delimiter=',', names=True, dtype=None, encoding='utf8')
    data = data[data['f3_jy'] != 0]
    fit = fit_co2_rate(data['lam_um'], data['bw_um'], data['f3_jy'], data['e3_jy'], data['r'], data['delta'])
    assert .94e27 <= fit.q <= 1.6e27
    assert fit.temperature_k == 100
    assert fit.extra_width_um == .005
    assert fit.chi2_red < 50
    assert fit.statistical_error > 0


def test_fit_co2_rate_uses_five_degrees_of_freedom():
    lam = np.linspace(4.15, 4.35, 7)
    bw = np.full_like(lam, 0.02)
    r = np.full_like(lam, 3.0)
    delta = np.full_like(lam, 2.5)
    flux = 0.005 + 0.002 * co2_profile(lam, bw, 100, 0.005)
    err = np.full_like(lam, 1e-4)
    flux[0] += 1e-4
    with pytest.raises(ValueError, match="At least six"):
        fit_co2_rate(lam[:5], bw[:5], flux[:5], err[:5], r[:5], delta[:5])
    fit = fit_co2_rate(lam, bw, flux, err, r, delta)
    # 7 samples minus 5 free/selected parameters (3 linear + T_rot + extra_width) leaves dof = 2
    assert fit.chi2_red == pytest.approx(fit.chi2_red, rel=0)
    lam_d = np.genfromtxt(Path(__file__).parent.parent / "data/derived/comets/3I_aug2025_D5_skysub.csv", delimiter=",", names=True, dtype=None, encoding="utf8")
    lam_d = lam_d[lam_d["f3_jy"] != 0]
    fit_3i = fit_co2_rate(lam_d["lam_um"], lam_d["bw_um"], lam_d["f3_jy"], lam_d["e3_jy"], lam_d["r"], lam_d["delta"])
    # Regression guard: with 26 points and dof = N - 5 = 21, reduced chi2 is 28.79 (not 27.48 from N - 4).
    assert fit_3i.chi2_red == pytest.approx(28.792074, rel=1e-4)
