# Post-challenge baseline (2026-12-05, commit f8a4730)

- `uv run pytest`: 202 passed, 1 failed (`test_r_dra_samples_full_baseline`, unchanged assertion). The run modified tracked `build.json` and `comets/index.json`; both were reverted.
- `uv run pytest -m network`: 9 passed in 23.55 s.
- `npx vitest run tests`: 58 passed. `npm run check`: 0 errors, 0 warnings.
- Production E2E: 73 passed (3.2 min); output in `post-challenge-production-e2e.txt`.

## API probes (api.breathingcomets.org)

- Cold `/v1/stack` (D3, 20 frames) at five arbitrary fields: 2.95, 2.91, 2.57, 2.67, 2.53 s.
- Tracked 29P `/v1/stack` (D5): MJD 61000–61040 200 in 5.50 s; 61150–61190 200 in 4.09 s; 60890–60930 404 NO_COVERAGE; without an interval 400 TRACK_INTERVAL_REQUIRED.
- `/v1/spectrum` GJ 436: 15.90 s, 304 points (286 saturated), 8 rejected; repeat 15.22 s (not cached because rejected > 0).
- `/v1/spectrum` HD 209458: 26.47 s, 352 points (293 saturated), 34 rejected.
- `/v1/spectrum` 83.82, −5.39 (Orion): 1 point, 387 rejected (354 insufficient valid pixels, 33 outside the reliable interior); Gaia warning.
- `/v1/resolve`: SIMBAD names 0.2–0.6 s; Horizons names 0.5–3.0 s; an unknown name returns 400 "Moving object is unresolved or ambiguous".
- Exposure index near R Dra: D6 last MJD 61203.86 (2026-06-12); D1/D4 last MJD 61307.99 (2026-09-25).
- Browser walkthrough: Gaia DR3 returned 503 for TRAPPIST-1 and Orion (retry shown).
