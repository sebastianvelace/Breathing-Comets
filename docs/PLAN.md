# Plan de acción después de Space Apps

Actualizado el 5 dic 2026. Este documento define **qué va a ser Breathing Comets, qué no va
a ser y en qué orden se construye**. Cada tarea dice qué archivo cambia, cómo se mide y cuándo
está terminada.

---

## 1. Alcance

### 1.1 Qué es

Breathing Comets es un **visor y medidor público de las imágenes de SPHEREx** que responde tres
preguntas, cada una con una precisión medida y publicada:

| # | Pregunta del usuario | Lo que entrega la app | Cómo se sabe que es confiable |
|---|---|---|---|
| A | "¿Este punto del cielo cambió?" | Película por fecha, Blink y Diff λ de cualquier campo de 0,05–0,5° | Tasa de falsas alarmas y de recuperación de Diff λ medida (E4) |
| B | "¿Cuál es el espectro de 0,75–5 µm de esta fuente?" | Fotometría forzada por exposición, con barras de error | Sesgo y dispersión contra 2MASS/WISE, y barras de error calibradas (E1, E2) |
| C | "¿Qué dice SPHEREx de cometas y asteroides?" | Censo de CO₂ en cometas y diámetros de asteroides cercanos | Inyección y recuperación (E5) y validación ciega (E6) |

**Usuarios:**
- docentes y estudiantes de física;
- astrónomos aficionados;
- astrónomos profesionales que quieren una mirada rápida antes de bajar los datos.

### 1.2 Qué NO es (fuera de alcance)

- **No reemplaza las herramientas de IRSA ni el catálogo oficial de SPHEREx.** Cuando exista
  fotometría oficial, la app se compara contra ella y no compite.
- **No mide fuentes extendidas.** Nebulosas y galaxias se ven, pero no se miden: la fotometría
  es de fuente puntual.
- **No agrega temas nuevos** fuera de A, B y C (nada de exoplanetas ni clasificación automática).
- **No tiene cuentas de usuario,** ni subida de archivos, ni app móvil nativa.
- **No usa Gaia DR4 todavía.** Se publicó en diciembre de 2026; migrar se decide después de E3.
- **No tiene CI.** Decidido el 5 dic 2026: las pruebas se corren a mano antes de cada despliegue
  (§6).
- **No relaja umbrales.** Si una prueba falla por un hecho de los datos, se documenta y la
  decisión queda en manos del dueño del proyecto (§7).

### 1.3 Cuándo termina este plan

El plan está completo cuando:

1. La página Method y `docs/VALIDATION.md` publican, para A, B y C, un número medido con su
   script reproducible.
2. La app avisa **antes** de que el usuario obtenga un resultado inservible: saturación, fuente
   extendida o un objeto que se mueve.
3. Existe una nota técnica enviada a *Research Notes of the AAS* con los resultados de B.

---

## 2. Fase 0: base de ingeniería (cerrada el 5 dic 2026)

| Tarea | Resultado | Archivos | Estado |
|---|---|---|---|
| 0.1 Caché de espectros | Antes, un espectro solo se guardaba si no tenía **ninguna** exposición rechazada, así que casi nunca se guardaba. Ahora se guarda si los rechazos son deterministas (borde, pocos píxeles válidos). No se guarda si hubo un error de red o si faltó Gaia. Además, la clave de caché incluye la versión del índice de exposiciones (`num_rows:max_t_min`) y de calibración (`SWCS`). GJ 436 (8 rechazos de borde): 25,3 s la primera vez y **0,007 s** las siguientes, en la API local. En producción tras el despliegue: **p50 0,216 s** en repetición (5/6 desde caché). | `packages/spxcore/spxcore/spectrum.py`, `packages/spxcore/spxcore/index.py`, `services/api/app/main.py`, `services/api/app/science.py`, `tests/test_api.py` | Hecho y desplegado (ajuste de clave de índice pendiente de próximo `make deploy-api`) |
| 0.2 Gaia robusto | **ARI Heidelberg dejó de servir DR3** (ahora solo tiene DR4), así que el respaldo de producción estaba roto. Además, ESA devolvía 503 el 5 dic. Se reemplazó ARI por GAVO `gaia.dr3lite` y se validó contra ESA en 6 conos adicionales (plano galáctico, Baade's Window denso con 6.239 fuentes, M31, Barnard, COSMOS y ε Indi): **100 % de coincidencia** en conteos e IDs, posiciones idénticas (`0,0 mas`) y movimientos propios dentro de `0,0008 mas/año`. Presupuesto del respaldo: 15 s. | `packages/spxcore/spxcore/known.py`, `tests/test_gaia_recovery.py`, `experiments/validate_gaia_gavo.py`, `docs/verification/gaia-gavo-validation-2026-12-05.json` | Hecho y desplegado |
| 0.3 Resolvedor | Un nombre inexistente decía "Moving object is unresolved or ambiguous". Ahora dice "No object with this name in SIMBAD, Sesame or JPL SBDB". | `packages/spxcore/spxcore/known.py` | Hecho y desplegado |
| 0.4 Espectro que se explica | La UI agrupa los rechazos por motivo (pocos píxeles válidos, borde, no se pudo leer). Avisa cuando la mitad o más de los puntos están saturados. El eje queda fijo en 0,7–5,1 µm. | `Explorer.svelte`, `SpectrumPlot.svelte`, `messages/*.json`, prueba en `e2e/polish.spec.ts` | Hecho y publicado |
| 0.5 Pruebas limpias | `pytest` ya no reescribe `build.json` ni `comets/index.json`: los pipelines aceptan una ruta de salida y las pruebas usan `tmp_path`. | `pipelines/build_info.py`, `pipelines/export_comets.py`, `tests/test_build_info.py`, `tests/test_comets_export.py` | Hecho |
| 0.6 Índice actualizado | El índice de la competencia (809.593 filas, hasta el 5 oct 2026) queda congelado porque lo fijan las pruebas de referencia. Las exposiciones nuevas van en archivos de actualización que la API carga encima: **+32.190 filas y +64.639 llaves S3**, semanas 2026W41–W43, hasta MJD 61339 (26 oct 2026). Al repetir el script no se agrega nada. | `pipelines/refresh_index.py`, `data/spherex_exposures_update.parquet`, `data/spherex_s3_keys_update.npz`, `spxcore/index.py`, `spxcore/s3.py`, `services/api/Dockerfile` | Hecho y desplegado |
| 0.7 Benchmark de latencia | Script con semilla fija: N campos al azar en la esfera, cada uno pedido en frío y repetido, más espectros. Respeta el límite de 30 peticiones por minuto. Producción antes (semilla 20261206, 30 campos, D4): imagen nueva p50 2,60 s, p95 5,14 s, máx. 11,04 s; imagen repetida p50 0,08 s; espectro p50 17,55 s y espectro repetido **p50 15,88 s** (sin caché). Después del despliegue (semilla 20261207): imagen nueva p50 2,54 s, p95 3,60 s, máx. 4,04 s; imagen repetida p50 0,19 s; espectro primero p50 35,52 s y **espectro repetido p50 0,22 s** (5/6 desde caché; 1 campo en el plano galáctico no se cacheó en la primera corrida). | `experiments/bench_latency.py`, `docs/verification/latency-2026-12-05-before.json`, `docs/verification/latency-2026-12-05-after.json` | Hecho |
| 0.8 Contexto Docker de la API | `.dockerignore` excluye `video/`, `apps/` salvo `apps/web/static/data`, `docs/`, `data/cache/` y demás archivos sin uso en la imagen (baja de ~411 MB a ~90 MB). | `.dockerignore`, `tests/test_api.py` | Hecho |

**Hallazgo de la Fase 0 sobre R Dra (cerrado con opción b):** con el índice actualizado, los detectores D1 y D4 en R Dra llegan hasta el 24 oct 2026, pero **D6 sigue terminando el 12 jun 2026**. La misión no observó R Dra con D6 después de esa fecha. Por decisión del dueño (§7.1, opción b), `test_r_dra_samples_full_baseline` ahora compara contra la última fecha D6 presente en el índice y queda documentado en `docs/FINDINGS.md`.

**Fase 0 cerrada** el 5 dic 2026 tras desplegar la API, verificar la mejora de latencia con semilla nueva (`20261207`), validar GAVO contra ESA en 6 conos, asegurar la clave de caché por versión de índice y calibración, reducir el contexto Docker y aplicar la decisión de R Dra.

---

## 2.5. Fase 0.5: honestidad científica (antes de la semana 1)

Correcciones urgentes derivadas de auditoría externa; cada punto lleva su prueba:

| # | Problema detectado | Corrección | Estado |
|---|---|---|---|
| 0.5.1 | `3I/ATLAS` se muestra en verde como "acuerdo" mezclando el valor preliminar (`0,94×10²⁷ s⁻¹`, `arXiv:2508.15469`) y el actualizado (`1,6×10²⁷ ±10% s⁻¹`, `arXiv:2512.07318`), cuando la app mide `1,17×10²⁷ s⁻¹` (~27 % por debajo). | Mostrar cada referencia por separado, marcar tensión frente al valor actualizado y cuantificar la contribución del factor `g` (`2,6×10⁻³` vs `2,86×10⁻³ s⁻¹`, ~9,1 % en `Q`). | Hecho |
| 0.5.2 | `29P` se compara solo con radio de 2007–2021 (`Bockelée-Morvan et al. 2022`, `doi:10.1051/0004-6361/202243241`) y `Festou et al. 2001`, que no son simultáneos, y su ajuste tiene `χ²ᵣ = 127,3 > 50` por encima del umbral propio. | Agregar JWST (`Faggi et al. 2024`, `doi:10.1038/s41550-024-02319-3`, CO y CO₂), separar referencias y marcar no simultaneidad y `χ²ᵣ > 50`. | Hecho |
| 0.5.3 | `235P` (`S/N_phys = 1,69`, `n_core = 0`), `C/2025 Q3` (`n_core = 0`) y `C/2014 UN271` (a 15 au) figuran como `detected`. | Regla secuencial post-hoc `(a) S/N_phys < 3 → not_detected` (`3σ` solo ahí); `(b) n_core = 0 → marginal`; `(c) χ²ᵣ ≥ 50 o r_au > 10 → with_systematics`; `(d) 3 ≤ S/N_phys < 5 → marginal`; `(e) resto → detected` (`14/3/2/1`), documentada en `FINDINGS.md` y `/method`. | Hecho |
| 0.5.4 | Grados de libertad del ajuste de CO₂ (`N − 4` vs parámetros libres reales de perfil) y extrapolación de `v = 0,85 r_h^-0,5 km/s` en cometas lejanos. | Corregir `spxcore/comets.py` y reexportar `co2_census_physical.csv` con `N − 5`; justificar el corte `10 au` en `/method` y `FINDINGS.md`. | Hecho |
| 0.5.5 | El aviso de privacidad niega analítica mientras existe Cloudflare Web Analytics y envío del objetivo consultado al servidor. | Minimizar registro en API (`--no-access-log`, caché normalizada por hash) y visor, y declarar honestamente en `/privacy` y `/es/privacy`. | Hecho |
| 0.5.6 | Buscar `"1P/Halley"` o `"46P/Wirtanen"` falla como ambiguo en SBDB aunque `"1P"` y `"46P"` funcionan. | Normalizar designación + nombre en `spxcore/known.py` manteniendo seguridad ante fragmentos (`240P` vs `240P-B`) y cubrir varios formatos con pruebas. | Hecho |

---

## 3. Fase 1: medir la precisión (el centro del plan)

Cada experimento vive en `experiments/<nombre>.py` y escribe
`docs/verification/<nombre>-<fecha>.json`. Los criterios de éxito se fijan **antes** de correr
el experimento. Los experimentos grandes corren contra una **API local**: la de producción
permite 30 peticiones por minuto y no debe saturarse.

### E1. Precisión del espectro de un clic (responde B) — prioridad 1

- **Muestra:** 300 estrellas de 2MASS PSC (consulta TAP a IRSA):
  - calidad `ph_qual = 'AAA'`;
  - sin vecina 2MASS a menos de 20″ que tenga Ks menor que la estrella + 3;
  - tres rangos de Ks: 8–10, 10–12 y 12–14 (100 estrellas cada uno);
  - mitad a |b| > 20° y mitad a |b| < 10°;
  - sin variables de Gaia DR3 (`phot_variable_flag`).
- **Medición:**
  - espectro de un clic en la API local;
  - fotometría sintética J, H y Ks integrando el espectro con las curvas de respuesta 2MASS;
  - W1 solo donde la cobertura de SPHEREx llega al borde de la banda.
- **Salidas:**
  - mediana y dispersión robusta (MAD) del cociente SPHEREx/2MASS por banda y por rango de Ks;
  - fracción de puntos saturados en función de Ks, por detector;
  - la magnitud Ks a la que la mitad de los puntos satura, que alimenta el aviso 2.2.
- **Éxito (fijado antes de ejecutar E1):**
  - Sesgo mediano: `|mediana − 1| < 3 %` en J, H y Ks para Ks 10–14 a `|b| > 20°` (reportando por separado `|b| < 10°`, Ks 8–10 por saturación y W1 donde exista cobertura).
  - Dispersión robusta (`σ_MAD` del cociente SPHEREx/2MASS): `σ_MAD < 5 %` en J, H y Ks para Ks 10–14 a `|b| > 20°`, y `σ_MAD < 8 %` para `|b| < 10°` y para W1.
  - Término de color (`J − Ks`): diferencia entre medianas del tercil azul y el tercil rojo `< 3 %` en J, H y Ks para Ks 10–14 a `|b| > 20°`.
  - Si no se cumple algún criterio, se publican el sesgo, la dispersión y el término de color medidos y la app los declara sin reajustar umbrales tras ver los datos.
- **Costo:** unos 20 s por espectro × 300 ≈ 2 h de API local.

### E2. ¿Son honestas las barras de error? (responde B) — prioridad 1

- **Muestra:** las estrellas de E1 que no están saturadas.
- **Medición:**
  - entre exposiciones de un mismo canal (|Δλ| < ancho de banda), *pull* =
    (fᵢ − mediana)/σᵢ;
  - desviación estándar robusta de los pulls por detector y por rango de brillo.
- **Éxito:** desviación de los pulls entre 0,9 y 1,1. Si no se cumple, se publica un factor de
  corrección por detector y se aplica en `spectrum.py`.

### E5. CO₂ de cometas con incertidumbre honesta (responde C) — prioridad 2

1. **Inyección y recuperación:** para cada cometa del atlas, se inyecta la banda de CO₂ del
   modelo físico con su misma geometría (r_h, Δ, canales) en sus propias imágenes sin coma.
   Así se mide el sesgo y la tasa de detección según Q. Cierra F4 (235P y C/2025 Q3 no tienen
   canales en el núcleo de la banda).
2. **Ajuste con la respuesta real:** se convoluciona con la respuesta del canal y se obtiene la
   posterior conjunta de Q, T_rot y v por MCMC. La suposición sobre la velocidad pasa a formar
   parte del intervalo. Cierra F10.
3. **H₂O de agosto de 3I/ATLAS:** se vuelve a derivar con el pipeline público o se elimina del
   sitio. Cierra S6.

- **Requisito:** traer al repositorio los generadores del censo (`research/11_band_physical.py`
  y afines). Cierra F11.
- **Éxito:** para S/N ≥ 5, el valor inyectado queda dentro del intervalo del 68 % en
  aproximadamente el 68 % de los casos.

### E6. Diámetros de asteroides sin hacer trampa (responde C) — prioridad 2 — prueba ciega

- **Requisito pendiente de código:** traer al repositorio los generadores de NEO del repositorio privado (`research/feasibility/neatm.py` y `research/feasibility/neo_cv_psf.py`) antes de re-ejecutar el ajuste desde píxeles crudos.
- **Muestra ciega predefinida (antes de evaluar resultados):**
  - **Muestra NEOWISE V2 (N = 50 NEOs):** los 50 NEOs ya listados en la validación cruzada (`apps/web/static/data/neo/validation_diameters.json`); el estimador NEATM recibe únicamente fotometría SPHEREx y `(H, G)` de MPC/SBDB, manteniendo `D_NEOWISE` y `pV` completamente ocultos hasta la evaluación final. Cierra F2.
  - **Muestra independiente (radar, ocultaciones y misiones espaciales):** todos los objetos de esa categoría (incluidos Eros, Itokawa, Bennu, Ryugu y Didymos) con al menos 5 exposiciones útiles en el índice SPHEREx vigente.
- **Criterios de éxito predefinidos (fijos antes de ver los resultados ciegos):**
  - Cobertura del intervalo del 68 %: entre **60 % y 76 %** de los diámetros de referencia quedan dentro del intervalo de 1σ del estimador (evaluado por separado en NEOWISE V2 y en la muestra independiente).
  - Sesgo mediano: `|mediana(D_SPHEREx / D_ref) − 1| ≤ 15 %`.
  - Dispersión robusta: `σ_MAD(D_SPHEREx / D_ref) ≤ 35 %`.
  - Todos los objetos de la muestra ciega se publican íntegros sin descartes ni reparametrizaciones posteriores.

### E3, E4, E7, E8 — prioridad 3 (después de E1, E2, E5 y E6)

- **E3. Astrometría:**
  - centroide en SPHEREx contra Gaia con paralaje del observador, en 100 estrellas con
    movimiento propio > 0,5″/año;
  - llevar el paralaje del observador a la fotometría forzada (cierra F9);
  - éxito: residuo medio < 0,05 px.
- **E4. Falsas alarmas de Diff λ:**
  - inyectar fuentes variables y móviles con la ePSF real en 200 campos y construir la curva de
    recuperación;
  - éxito: publicar la amplitud mínima recuperada al 90 % y la tasa de falsas alarmas por campo.
- **E7. Variabilidad:** periodograma de R Dra con bootstrap, comparado con AAVSO.
- **E8. Reproducibilidad (`make reproduce`):** regenera desde tablas locales todos los productos de
  `pipelines/` (`channels_lite`, `export_comets`, `landing_3i`, `comet_pages`, `landing_media`,
  `neo_validation_references`, `build_info`), verifica coincidencia byte a byte explicando los
  campos volátiles (`generated`, `git.commit`) y documenta explícitamente qué generadores
  (`research/11_band_physical.py`, `13_census_physical.py`, `feasibility/neatm.py`,
  `feasibility/neo_cv_psf.py`, `28_export_static.py`) siguen pendientes en el repositorio privado.

---

## 4. Fase 2: producto (en paralelo a la Fase 1)

| # | Tarea | Especificación | Terminado cuando |
|---|---|---|---|
| 2.1 | Seguir objetos móviles en el Explorer | Hoy, buscar "29P" o "Ceres" solo enlaza a otra página, aunque la API ya sigue objetos (`track`, ventanas ≤ 45 días; 29P en 4–5,5 s). El Explorer pide `/v1/stack?track=…&t0&t1` con una ventana de 45 días y un selector de ventanas para recorrer el período cubierto. | Buscar 29P muestra la película centrada en el cometa; E2E contra producción. |
| 2.2 | Aviso previo de saturación | Al resolver un nombre se consultan Ks (2MASS) y W1 (WISE). Si la estrella es más brillante que el umbral medido en E1, se muestra "Esta estrella satura SPHEREx en D1–D4: su espectro no será confiable" antes del clic. | Vega y GJ 436 muestran el aviso; una estrella de Ks 12 no. |
| 2.3 | Descargar el espectro | Botones CSV, ECSV 1.0 y VOTable 1.4 con `obs_id`, `det`, `s3_key`, λ, flujo, error, saturación y procedencia completa (versión del índice, SWCS, commit, fecha, coordenadas/`track`, ventana). | Los archivos descargados se validan con `astropy` y conservan valores y procedencia. |
| 2.4 | Documentar la API | Página `/api` generada desde el OpenAPI de FastAPI, con límites de uso y un ejemplo en Python. | Enlazada desde el pie de página. |
| 2.5 | Archivo citable | `CITATION.cff` en la raíz, créditos de autor y universidad en `/about`, y release en GitHub con Zenodo. | Hay un DOI en el README. |

Fuera de esta fase: exportar FITS, notas de campo automáticas con SIMBAD y
auditorías de accesibilidad. Se reconsideran cuando terminen E1 y E2.

---

## 5. Fase 3: documentación y publicación

1. **`docs/VALIDATION.md`:** una sección por experimento con la pregunta, la muestra, el número,
   la gráfica y el comando para reproducirlo.
2. **README corto:** qué es, capturas, los tres números principales (A, B, C) con enlace a
   VALIDATION, cómo correrlo.
3. **Historia aparte:** `STATUS.md` y `FINDINGS.md` se mueven a `docs/history/` sin cambios, y
   desde aquí se lleva un `CHANGELOG.md`.
4. **La página Method** cita los números de VALIDATION, no números escritos a mano.
5. **Nota RNAAS** (máximo 1000 palabras y una figura): "Forced ePSF photometry from public
   SPHEREx Level-2 images: accuracy against 2MASS". Se basa en E1 y E2. Si E5 sale bien, una
   segunda nota sobre el censo de CO₂.

---

## 6. Pruebas: lo mínimo, corrido a mano

No hay CI. Antes de cada despliegue se corre esto:

```sh
uv run pytest -q                  # ~25 s; 207 pasan, 0 fallan (9 de red deseleccionadas)
cd apps/web
npm run check && npx vitest run tests && npm run build
PLAYWRIGHT_BASE_URL=https://breathingcomets.org npx playwright test --trace off   # después de desplegar
```

**Regla:** cada arreglo trae **una** prueba, la más simple que falle sin el arreglo. No se agregan
suites nuevas ni se reescriben las existentes.

---

## 7. Decisiones del dueño del proyecto

1. **R Dra D6 (resuelto — opción b).** El índice actualizado demuestra que la misión no observó
   R Dra con D6 después del 12 jun 2026. Se aplicó la opción **(b)**: `test_r_dra_samples_full_baseline`
   pide la última fecha D6 disponible en el índice y el motivo quedó documentado en `docs/FINDINGS.md`.
2. **Gaia DR4 (resuelto — seguir con DR3).** Seguir con DR3 hasta terminar E3, y migrar a DR4
   como un cambio aparte, medido y documentado.
3. **Despliegue de la API (Fase 0 cerrada; cambios incrementales pendientes).** La Fase 0 quedó
   desplegada y verificada. Los ajustes posteriores (clave de caché con versión de índice y
   `.dockerignore`) quedan listos para el próximo `make deploy-api`.

---

## 8. Calendario

| Semanas | Trabajo |
|---|---|
| 0 (cerrada) | Fase 0 |
| 1 | Despliegue y benchmark posterior cerrados; tarea 2.1 (objetos móviles) |
| 2–3 | E1 y E2, tarea 2.2 (aviso de saturación) |
| 4–6 | Generadores en el repo, E5 y E6, tarea 2.3 (descarga) |
| 7 | VALIDATION.md, README, Method y la nota RNAAS |
| 8+ | E3, E4, E7 y tareas 2.4–2.5 |

## 9. Línea base y evidencia

- `docs/verification/post-challenge-baseline-2026-12-05.md`: estado antes de la Fase 0 (suites,
  sondeos de la API, recorrido en el navegador).
- `docs/verification/post-challenge-production-e2e.txt`: 73/73 en producción antes de la Fase 0.
- `docs/verification/latency-2026-12-05-before.json`: benchmark de la API desplegada antes de
  la Fase 0.
- `docs/verification/latency-2026-12-05-after.json`: benchmark de la API desplegada después de
  la Fase 0 (semilla 20261207).
- `docs/verification/gaia-gavo-validation-2026-12-05.json`: comparación GAVO `gaia.dr3lite` vs
  ESA `gaiadr3.gaia_source` en 6 conos.
