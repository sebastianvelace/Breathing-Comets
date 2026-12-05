<h1 align="center">Breathing Comets</h1>

<p align="center"><b>A public time machine for the SPHEREx infrared sky.</b><br/>
Play real exposures, blink two dates, subtract the sky at matched wavelengths and click any
position for a measured spectrum. Then follow the same data to comets that exhale CO₂ and to
near-Earth asteroids sized after NEOWISE. English and Spanish throughout.</p>

<p align="center">
  <a href="https://breathingcomets.org"><b>Open the live app →</b></a> ·
  <a href="https://breathingcomets.org/es">Español</a> ·
  <a href="https://youtu.be/HesQRt7UJUs">Demo video</a> ·
  <a href="https://breathingcomets.org/method">Method</a>
</p>

<p align="center">NASA Space Apps Challenge 2026 · Challenge <b>“Planet X and SPHEREx”</b> (advanced) ·
Team <b>Breathing Comets</b>, Duitama virtual site</p>

<p align="center"><img src="docs/media/landing.jpg" alt="Landing page with real 3I/ATLAS SPHEREx frames in the hero" width="100%"/></p>

| | |
|---|---|
| **Live application** | https://breathingcomets.org ([Español](https://breathingcomets.org/es)) |
| **Demo video** | https://youtu.be/HesQRt7UJUs |
| **Sky Explorer** | https://breathingcomets.org/explore?target=barnard |
| **Comet atlas** | https://breathingcomets.org/comets |
| **Small-Body Lab** | https://breathingcomets.org/neo |
| **Method and limitations** | https://breathingcomets.org/method |
| **Credits and sources** | https://breathingcomets.org/about |
| **Terms of use · Privacy** | https://breathingcomets.org/terms · https://breathingcomets.org/privacy |
| **Public API** | https://api.breathingcomets.org/v1/health |

---

## Contents

1. [The challenge and how we answer it](#1-the-challenge-and-how-we-answer-it)
2. [Tour of the app](#2-tour-of-the-app)
3. [Results on the five challenge targets](#3-results-on-the-five-challenge-targets)
4. [Comets and asteroids: the science extensions](#4-comets-and-asteroids-the-science-extensions)
5. [How it works](#5-how-it-works)
6. [Validation and evidence](#6-validation-and-evidence)
7. [Known limitations](#7-known-limitations)
8. [Run it locally](#8-run-it-locally)
9. [Repository map](#9-repository-map)
10. [Data, credits and licence](#10-data-credits-and-licence)

---

## 1. The challenge and how we answer it

> *“Create a public-facing web tool to display images of the sky from the SPHEREx
> mission, making it easy for anyone to quickly see how they change over time.”*

Pluto was found by comparing two photographs of the same sky. SPHEREx photographs
the whole sky in 102 infrared colours every six months, and is especially
sensitive to hydrogen, water, CO₂ and CO. Breathing Comets turns those images into
something anyone can blink, compare and measure.

| Requirement or optional goal | Where it lives in the product |
|---|---|
| Enter RA/Dec | Search bar accepts decimal or sexagesimal coordinates and star names (SIMBAD); comet and asteroid designations (JPL) link to their tracked pages |
| Show a region as a short video | Timeline with play/pause, visits grouped by date, north-up frames |
| Spot moving objects | **Blink** A↔B, **Diff λ** matched-wavelength subtraction, Gaia DR3 marker propagated to each frame's epoch (proper motion + observer parallax) |
| Five test targets | Barnard's Star, ε Indi B, WISE 0855−0714, RW Aurigae and R Draconis are precomputed for six detectors each, with guided field notes |
| C1 – easy to update | Exposure index rebuilt from the public S3 bucket; DR1 and QR3 collections are served without code changes |
| C2 – 102 bands, co-adding, on-the-fly spectra | Cube mode with the real DR1 HiPS spectral cube in Aladin; detector stacks; **one-click forced-ePSF spectrum** streamed from the API |
| C3 – add or subtract epochs | Diff λ against other visits at compatible wavelengths |
| C4 – selectable field of view | `fov` from 0.05° to 0.5° |
| C5 – Gaia and WISE overlays | Epoch-aware Gaia DR3; AllWISE and 2MASS layers in Aladin |
| C6 – coordinates in the URL, embeddable | The full view state is in the URL; `/embed` route |
| C7 – metadata and contamination flags | Pixel and flag inspector, frame properties, link to the original FITS file |
| C8 – Astropy and Aladin | Backend on Astropy + reproject; Aladin Lite 3.8.2 |
| Molecules named in the challenge | Comet atlas measures CO₂ and CO band emission with full diagnostics |

## 2. Tour of the app

All screenshots are of the deployed site and show real SPHEREx data.

### Sky Explorer: see the sky change

<table>
<tr>
<td width="50%"><img src="docs/media/explorer.jpg" alt="Sky Explorer on Barnard's Star with field notes and the epoch-aware Gaia marker"/><br/>
<b>Story mode.</b> Pick a challenge target or search any star, name or RA/Dec. Each field says
<i>what to look for</i>; the Gaia DR3 cross follows the star at every frame's date (proper motion
+ observer parallax).</td>
<td width="50%"><img src="docs/media/blink.jpg" alt="Blink comparison of Barnard's Star between 2025-08-27 and 2026-09-02, magnified"/><br/>
<b>Blink two dates.</b> One tap compares the longest baseline within one band width
(here 2025-08-27 ↔ 2026-09-02, magnified 7×). Barnard's Star visibly leaves its Gaia
position.</td>
</tr>
<tr>
<td width="50%"><img src="docs/media/diff.jpg" alt="Diff lambda: wavelength-matched difference image of Barnard's Star"/><br/>
<b>Diff λ.</b> Each frame minus a static-sky reference built from other visits at the same
wavelength: what moved shows up yellow where it is and blue where it was.</td>
<td width="50%"><img src="docs/media/spectrum.jpg" alt="Live forced-ePSF spectrum streamed after a click, next to the deblended reference spectrum"/><br/>
<b>Click for a spectrum.</b> A forced-ePSF spectrum streams point by point from every
covering exposure (0.75–5.0 µm), beside the deblended reference spectrum of the target.</td>
</tr>
</table>

- **Epoch / Blink / Diff λ / Cube.** Play every exposure on a time ruler; every frame keeps its
  detector, wavelength, date, observation ID and source.
- **Lab mode.** Pixel and quality-flag inspector, link to the original FITS file and a
  lazy-loaded Aladin Lite viewer with the real DR1 spectral cube, Gaia and 2MASS layers.
- **Share and embed.** “Share this view” copies the exact observation; `/embed` serves it.
- **Moving objects.** Searching a comet or asteroid explains why a fixed field cannot follow it
  and links to its tracked comet page, the atlas or the Small-Body Lab.
- **Works when the API is down.** The five targets and the tracked comet plates ship as static
  SPXF packages (covered by an E2E test that blocks the API).
- **Guided tour** offered, never forced; keyboard-operable; English and Spanish.

### Comets that breathe CO₂

<table>
<tr>
<td width="50%"><img src="docs/media/comets.jpg" alt="Comet atlas: Q(CO2) against heliocentric distance for 20 comets"/><br/>
<b>Comet atlas.</b> Q(CO₂) for 20 comets with 16–84 % intervals; detections, measurements
with systematics, marginal and unreliable cases are drawn differently.</td>
<td width="50%"><img src="docs/media/comet-spectrum.jpg" alt="3I/ATLAS spectrum around the CO2 band, compared with published values"/><br/>
<b>3I/ATLAS.</b> Sky-subtracted spectrum around the 4.26 µm CO₂ band, compared with the
published values and with full provenance.</td>
</tr>
<tr>
<td width="50%"><img src="docs/media/comet-3i.jpg" alt="3I/ATLAS detail page with real tracked SPHEREx frames"/><br/>
<b>Tracked plates.</b> Real SPHEREx frames centred on the comet with the JPL Horizons
ephemeris for SPHEREx as observer; a band image is never called a gas map.</td>
<td width="50%"><img src="docs/media/neo.jpg" alt="Small-Body Lab: diameter versus absolute magnitude and the NEOWISE cross-validation plot"/><br/>
<b>Small-Body Lab.</b> 34 thermal sizes for near-Earth asteroids after NEOWISE, each with
its interval, evidence tier and ±35 % systematic floor, checked against 50 NEOWISE objects.</td>
</tr>
</table>

### On a phone, in two languages

<table>
<tr>
<td width="25%"><img src="docs/media/mobile-explorer.jpg" alt="Explorer on a phone"/></td>
<td width="25%"><img src="docs/media/mobile-comet.jpg" alt="3I/ATLAS page on a phone"/></td>
<td width="25%"><img src="docs/media/mobile-neo.jpg" alt="Small-Body Lab on a phone"/></td>
<td width="25%"><img src="docs/media/landing-es.jpg" alt="Spanish landing page"/></td>
</tr>
<tr>
<td align="center">Explorer</td><td align="center">3I/ATLAS</td><td align="center">Small-Body Lab</td><td align="center">Español</td>
</tr>
</table>

### Method, credits and legal pages

Ten data-driven method sections (every table is read from the shipped JSON), explicit
limitations, full source credits, a statement on AI use, and plain-language
[Terms of use](https://breathingcomets.org/terms) and
[Privacy notice](https://breathingcomets.org/privacy) in English and Spanish: no
accounts, no cookies, no analytics; independent project, not endorsed by NASA or any agency.

## 3. Results on the five challenge targets

All values below are displayed in the product with their caveats and were
recomputed from the shipped data files in the
[final numerical audit](docs/audits/final-2026-11-15/README.md).

| Target | What SPHEREx shows | Reference | Caveat kept in the product |
|---|---|---|---|
| **Barnard's Star** | Proper motion **10.6 ± 0.4″/yr** | Gaia 10.39″/yr | Formal error ±0.10″/yr; ±0.4 reflects frame systematics (saturated core, 3 useful visits). Parallax not measurable. |
| **ε Indi B** | Proper motion **4.75 ± 0.04″/yr**; differential parallax **271 ± 20 mas**; methane ratio 5.4× | Gaia DR3 4.68″/yr, 270.7 mas | Per-visit bootstrap (9 visits); dropping one control star gives 277–294 mas. Ba/Bb orbit not modelled. |
| **WISE 0855−0714** | ≈ 0 below 3.8 µm (deblended from a Gaia star 6.8″ away); synthetic W2 **0.45 ± 0.02 mJy** | Published W2 13.89 mag (0.48 mJy); CatWISE2020 0.51 mJy | 14 % of the W2 band lies beyond SPHEREx's 5.0 µm limit (tail sensitivity 0.41–0.49 mJy). |
| **R Draconis** | Variability timescale **≈ 229 d (225–241)**; amplitude 2.0 mag (0.9 µm) → 0.7 mag (4.4 µm) | Catalogued period 245.6 d | Only 1.9 cycles observed; frequency resolution ≈ 123 d, so this is consistency, not an independent period. |
| **RW Aurigae** | 2025-09 → 2026-09: optical ×1.8, 4–5 µm ×0.5 (anti-correlated) | SPLICES ice target (Class II YSO) | Three epochs only. |

## 4. Comets and asteroids: the science extensions

**Comets that breathe CO₂.** For 3I/ATLAS in August 2025 the product reports
Q(CO₂) = **1.17 × 10²⁷ s⁻¹** (16–84 %: 0.86–1.38 × 10²⁷), reproduced from the
sky-subtracted D5 spectrum with a physical band model. It agrees with the
preliminary published 0.94 × 10²⁷ s⁻¹ and lies **below** the updated
1.6 × 10²⁷ s⁻¹ ± 10 % (Lisse et al. 2025, 2026); the product states this plainly.
For 29P, Q(CO) = **4.5 × 10²⁸ s⁻¹** lies inside the published 2.9–5.6 × 10²⁸ s⁻¹
range. Both are *consistency checks*, not independent discoveries. The December
3I fit carries its poor-fit caveat; a plate taken in the CO₂ band is labelled as a
band image, never as a gas map; an unsupported August H₂O comparison is withheld.

**Asteroid sizes after NEOWISE.** From 86 candidates the catalog publishes
**11 tier-A and 17 tier-B diameters (7 potentially hazardous) plus 6 provisional
entries**; no tier-C result is published. NEATM calibration uses η = 1.48 ± 0.44.
A retained cross-validation diagnostic against **50 NEOWISE objects** gives
−33 % / +36 % dispersion (p16/p50/p84 = 0.672/1.019/1.358); because each held-out
template used its own NEOWISE diameter, this is labelled a diagnostic, not a blind
accuracy test. Example: 2025 YH5, D = 0.949 km (0.610–1.363), tier A, single visit,
low inferred albedo flagged “check H”.

## 5. How it works

```mermaid
flowchart LR
  S3[(SPHEREx L2 DR1/QR3<br/>public S3)] --> CORE
  HORIZONS[JPL Horizons / SBDB] --> CORE
  GAIA[Gaia DR3 TAP<br/>+ validated mirror] --> CORE
  CORE[spxcore<br/>FITS layout · calibration ·<br/>north-up cutouts · flags ·<br/>ePSF photometry · ephemerides] --> API
  CORE --> PIPE[pipelines/<br/>reproducible packaging]
  API[FastAPI on Fly.io<br/>NDJSON spectra · persistent cache] --> WEB
  PIPE --> STATIC[(static SPXF packages<br/>+ product JSON)] --> WEB
  WEB[SvelteKit static site on Cloudflare Pages<br/>SPXF worker · WebGL2 plates · lazy Aladin]
```

**Scientific core (`packages/spxcore`).** Resolves canonical public-S3 keys from an
index of **841,783 D4–D6 exposures** (the 809,593 of the challenge snapshot plus
32,190 published through 26 Oct 2026, added by `pipelines/refresh_index.py`); reads the physical FITS layout (raw and
RICE-compressed, only the required extensions); uses the full-resolution spectral
calibration (`cal-swcs-v5`) for all 102 channels (0.753–4.988 µm); reprojects
north-up cutouts with Astropy/reproject; applies the official flag mask; samples
visits across time; chunks Horizons ephemeris requests; and fetches large reference
tables in validated byte ranges keyed by ETag.

**One-click spectra.** Sampled normalized effective PSF, weighted amplitude-plus-
background fit, header pixel solid angle and official photometry mask, no aperture
correction. Clicked stars are matched at the displayed epoch before the spectrum
request. Calibration ratios against 41 reference stars: J 0.982, H 1.008,
Ks 1.011, W1 0.972, W2 0.996; three live-API stellar spectra passed ±5 % checks in
Ks and W2.

**API (`services/api`, `https://api.breathingcomets.org/v1`).**
`/health`, `/resolve`, `/exposures`, `/stack`, `/diff`, `/spectrum` (NDJSON
stream), `/gaia`, `/known` and `/fits`, all with bounded query parameters. One warm
Fly machine with an encrypted 5 GB cache.

**Frontend (`apps/web`).** Svelte 5 / SvelteKit static build; a Comlink worker
decodes the custom SPXF binary progressively into R32F/R16UI WebGL2 texture arrays;
uPlot spectra; Aladin Lite imported only in Lab mode; Paraglide i18n with `/es`
prefix; initial landing JavaScript ≈ 76 KB gzip (budget 90 KB).

## 6. Validation and evidence

Nothing is counted as passing unless it was observed. Raw outputs are retained in
[`docs/verification/`](docs/verification) and the history in
[`docs/STATUS.md`](docs/STATUS.md).

| Check | Result | When |
|---|---|---|
| Production browser suite (Playwright, Chromium, 14 spec files) | **73 / 73 passed** against https://breathingcomets.org | Re-run 2026-11-15 |
| Python acceptance (offline) | **202 passed, 1 known failure** (R Dra D6 baseline, see §7), 9 network tests deselected | Re-run 2026-11-15 |
| Python real-network suite (S3, IRSA, Horizons) | 9 / 9 passed | Recorded in STATUS.md |
| Frontend unit tests (Vitest) | **58 / 58 passed** (incl. parallax vs Astropy/DE440, ≤ 4.67 mas) | Re-run 2026-11-15 |
| Type check (`svelte-check`) | 0 errors, 0 warnings | Re-run 2026-11-15 |
| Production build | passes | Re-run 2026-11-15 |
| Numerical audit of every displayed figure | **33 PASS, 0 FAIL, 13 NOTE** | [audit](docs/audits/final-2026-11-15/README.md) |
| Original reference assertions | all 25 retained unchanged (30 total) | AST comparison |
| Mobile Lighthouse, landing | Performance 98 · Accessibility, Best Practices, SEO 100 · LCP 1.17 s · CLS ≈ 0 | [performance.json](docs/verification/performance.json) |
| Live API health | HTTP 200, `ok: true`, 809,593 rows, DR1 + QR3 | 2026-11-15 |

The browser suite covers real API clicks, Aladin frame 85, all five targets with
the API blocked, iPhone playback and sharing, restored URLs, language switches,
keyboard-only tour, NEO intervals and script-disabled readability.

Defects found and fixed during the build (Horizons URI truncation, 29P
designation, CORS for tests, NaN wavelength at saturated pixels, visit-sampling
edge case, hydration races, stale locale state, Gaia mirror recovery, observer
parallax) are documented with evidence in [`docs/FINDINGS.md`](docs/FINDINGS.md).

Post-challenge work is planned in [`docs/PLAN.md`](docs/PLAN.md): measured accuracy for
every number the app shows, then product and documentation.

## 7. Known limitations

Stated here and on the method page, never hidden:

- **R Draconis D6 coverage** ends 2026-06-12; the internal acceptance target of a
  September baseline fails and is reported as failing. The index refreshed through
  26 Oct 2026 confirms that the mission has no later D6 exposure of this field.
- **Cold arbitrary fields** can take longer than the 4 s goal (observed 2–22 s on
  first acquisition); prepared targets and warm fields are fast.
- **Moving objects** (comets, asteroids) are not tracked inside the Explorer: a
  search explains this and links to the tracked comet pages, the atlas or the
  Small-Body Lab.
- **JPL Small-Body Identification** can time out; it is shown as unavailable, never
  as an empty result.
- **No continuum-subtracted gas maps** are produced; band images are labelled as such.
- The NEOWISE comparison is a **diagnostic, not a blind test**; asteroid sizes carry
  a ±35 % systematic floor.
- No alerts or planetary-defence decisions are issued.

## 8. Run it locally

Requires **Node 24 / npm 11** (the lockfile is not accepted by `npm ci` on npm 10)
and **Python 3.13** with [uv](https://docs.astral.sh/uv/).

```sh
uv sync --frozen
cd apps/web
npm ci
npm run dev          # uses the public API by default
```

Run the backend from the repository root (uses the exposure/key indices in `data/`):

```sh
make api             # granian on http://127.0.0.1:8000
```

Set `VITE_API_BASE=http://127.0.0.1:8000` when building or starting the frontend to
use it. API caches go to `data/cache`.

### Verify

```sh
uv run pytest                  # offline acceptance
uv run pytest -m network       # real S3/IRSA/Horizons
cd apps/web
npm run check                  # run check, vitest and build sequentially
npx vitest run tests
npm run build
npx playwright test --trace off
PLAYWRIGHT_BASE_URL=https://breathingcomets.org npx playwright test --trace off
```

## 9. Repository map

```
apps/web/            SvelteKit app: routes (/, explore, comets, neo, method, about, embed, aladin),
                     WebGL2 viewer, SPXF worker, Paraglide i18n, Vitest and Playwright suites
packages/spxcore/    scientific core: s3, index, fitsio, calib, cutout, flags, psf,
                     spectrum, sky, ephem, comets, known, spxf
services/api/        FastAPI app, Dockerfile and fly.toml
pipelines/           reproducible packaging: targets, diffs, comets, NEO references,
                     landing media, build info, submission text
data/                retained exposure/S3-key indices and derived measurements
tests/               Python acceptance, contract, numerical and network tests
docs/                BUILD guide, STATUS log, FINDINGS, audits, verification outputs,
                     demo script and submission text
```

## 10. Data, credits and licence

- **SPHEREx** L2 DR1/QR3 images and the DR1 HiPS spectral cube: NASA/JPL-Caltech/IRSA.
- **Gaia DR3**: ESA/Gaia/DPAC. **2MASS**, **WISE/AllWISE**, **NEOWISE**: via IRSA/IPAC.
- **Horizons, SBDB, Small-Body Identification**: NASA/JPL. **SIMBAD, Aladin Lite**: CDS, Strasbourg.
- Comparisons: Lisse et al. 2025 (RNAAS) and 2026 (ApJL 1000, L52) for 3I/ATLAS;
  Bockelée-Morvan et al. 2022 for 29P. Astropy Collaboration 2022; reproject.

Sky plates are real mission data; the interface's decorative starfield is separate
and never presented as an observation. This is an independent Space Apps project,
not a NASA product, and uses no NASA or agency logo anywhere. See the
[Terms of use](https://breathingcomets.org/terms) and
[Privacy notice](https://breathingcomets.org/privacy).

**Use of AI.** AI-assisted tools were used for software implementation, debugging,
documentation and test preparation. Scientific statements are tied to retained
measurements, catalogue values or cited publications, and the numerical audit
re-derives every displayed figure.

Project code: **GNU GPL v3** ([LICENSE](LICENSE)). Third-party code, fonts and data
keep their own terms: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
