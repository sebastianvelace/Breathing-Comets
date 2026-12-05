# Plan de acción después de Space Apps (desde el 5 dic 2026)

La competencia terminó. Ahora el objetivo es otro: que Breathing Comets sea una
herramienta que un físico pueda usar y citar. Para eso, cada número que muestra
la app debe tener una precisión medida, una prueba automática que la proteja y
una conclusión que se pueda publicar.

Este documento tiene tres partes: lo que medimos hoy (§1), las reglas del plan
(§2) y el trabajo por fases, cada tarea con su criterio de "terminado" (§3–§7).

---

## 1. Línea base medida el 5 dic 2026

### 1.1 Pruebas

| Suite | Resultado | Nota |
|---|---|---|
| Python sin red (`uv run pytest`) | 202 pasan, 1 falla | Falla `test_r_dra_samples_full_baseline` (la misma de siempre) |
| Python con red (`-m network`) | 9 / 9 | 23,6 s |
| Vitest (`npx vitest run tests`) | 58 / 58 | |
| `npm run check` | 0 errores, 0 advertencias | |
| E2E contra producción | **73 / 73** | 3,2 min |

### 1.2 Recorrido de un usuario contra producción

| # | Hallazgo | Evidencia | Gravedad |
|---|---|---|---|
| H1 | **El espectro casi nunca queda en caché.** La API solo lo guarda si no hubo ninguna exposición rechazada (`if count and not rejected`). Casi todo campo real tiene rechazos por borde de detector, así que cada clic repite 15–26 s de trabajo. | GJ 436: 15,9 s la primera vez y 15,2 s la segunda (8 rechazos). HD 209458: 26,5 s (34 rechazos). | Alta |
| H2 | **Las estrellas brillantes saturan y la app no lo advierte antes.** El usuario busca Vega o GJ 436 y recibe una imagen bonita y un espectro inservible. | GJ 436: 286 de 304 puntos saturados. HD 209458: 293 de 352. | Alta |
| H3 | **Un espectro vacío no explica por qué.** En la nebulosa de Orión: "1 measured points · 387 unavailable exposures". El eje x va de 0 a 9 µm, aunque SPHEREx cubre 0,75–5,0 µm. | 354 rechazos son "Insufficient valid pixels" y 33 son "outside the reliable detector interior". La API envía el motivo, pero la UI no lo muestra. | Media |
| H4 | **Gaia DR3 falla de forma intermitente** (503) y el marcador desaparece. | TRAPPIST-1 y Orión mostraron "Gaia DR3 unavailable — retry". | Media |
| H5 | **El mensaje de error del resolvedor confunde.** Un nombre inexistente responde "Moving object is unresolved or ambiguous". | `/v1/resolve?q=xyzzy-not-a-star` → 400. | Baja |
| H6 | **La API ya sigue objetos en movimiento, pero el Explorer no lo usa.** `track` funciona en `/v1/stack`, `/v1/diff` y `/v1/spectrum` con ventanas de hasta 45 días. | 29P seguido: 5,5 s (MJD 61000–61040) y 4,1 s (61150–61190). | Alta (oportunidad) |
| H7 | **El índice de exposiciones está congelado.** Llega hasta MJD 61308 (25 sep 2026). En R Dra, el detector D6 termina el 12 jun 2026. Si hay datos nuevos, la falla de R Dra se resuelve con datos, sin relajar la prueba. | `/v1/exposures` en R Dra, por detector. | Alta |
| H8 | **`pytest` modifica archivos versionados** (`apps/web/static/data/build.json` y `comets/index.json`). | `git status` después de correr la suite. | Media |
| H9 | **No hay integración continua.** Toda la verificación anterior fue manual. | No existe `.github/workflows/`. | Alta |
| H10 | **Un campo nuevo tarda hoy 2,5–3,0 s**, mejor que los 5–20 s documentados. La muestra es chica y no permite publicar un percentil. | 5 campos al azar en D3. | Info |

### 1.3 Pendientes heredados de las auditorías (docs/FINDINGS.md)

- **F2:** no existe una validación cruzada ciega del estimador de diámetros de NEO.
- **F4:** no hay inyecciones de CO₂ con la misma geometría de cada cometa. Esto afecta a 235P y C/2025 Q3, cuyas detecciones no tienen canales en el núcleo de la banda.
- **F10:** no hay ajuste convolucionado con la respuesta espectral real ni incertidumbre conjunta.
- **F3:** la covarianza entre píxeles remuestreados no se representa.
- **F9:** la fotometría forzada sigue usando movimiento baricéntrico, sin paralaje del observador.
- **F11:** los generadores de varios resultados (cometas, NEO) no están en el repositorio.
- **S6:** el H₂O de agosto de 3I/ATLAS sigue retenido.
- **LCP:** no se volvió a medir después del rediseño.

---

## 2. Reglas del plan

1. **Primero la medición, después la frase.** Ningún texto de la app afirma una
   precisión que no salga de un experimento del §4 con su archivo de resultados.
2. **Toda conclusión trae su prueba.** Cada experimento deja un script en
   `experiments/`, una salida en `docs/verification/` y una prueba que falla si el
   número cambia más de lo tolerado.
3. **Nunca se relaja un umbral para que una prueba pase.** Si hay que cambiar un
   umbral, se documenta el motivo y se registra en `FINDINGS.md`.
4. **Reproducible desde cero.** `make reproduce` debe poder regenerar todos los
   números públicos desde los FITS de S3, con hashes.
5. **Primero lo pequeño y verificable.** Cada fase termina con algo desplegado y
   medido.

---

## 3. Fase 0: base de ingeniería (1–2 semanas)

Arregla lo que hoy hace lenta o frágil la app, y deja la verificación automática.

| Tarea | Qué hacer | Terminado cuando |
|---|---|---|
| 0.1 CI | Workflow de GitHub Actions en cada push: `pytest`, `ruff`, `vitest`, `npm run check`, `build` y E2E local. Workflow nocturno: `pytest -m network` y E2E contra producción. | Insignia verde en el README; un fallo nocturno abre un issue. |
| 0.2 Caché de espectros (H1) | Guardar en caché cuando los rechazos son deterministas (borde, píxeles insuficientes, saturación). No guardar cuando hay errores transitorios (red, S3, Gaia). Agregar un contador de aciertos al log. | La segunda petición de GJ 436 tarda < 0,5 s; prueba de regresión en `tests/test_api.py`. |
| 0.3 Higiene de pruebas (H8) | Las pruebas escriben en `tmp_path`, nunca en `apps/web/static/data`. | `git status` queda limpio después de `pytest`. |
| 0.4 Gaia robusto (H4) | Caché persistente por cono, reintento con backoff y un tercer espejo (VizieR I/355). El marcador muestra de qué servicio vino. | 0 fallas de Gaia en 200 campos al azar del benchmark 0.6. |
| 0.5 Mensajes claros (H3, H5) | El resolvedor distingue "nombre desconocido" de "objeto móvil ambiguo". El espectro agrupa los rechazos por motivo ("354 sin píxeles válidos: nebulosa brillante o saturación"). El eje x se fija en 0,7–5,1 µm. | Pruebas E2E para un campo de Orión y un nombre inexistente. |
| 0.6 Benchmark reproducible (H10) | `experiments/bench_latency.py`: 200 campos al azar (semilla fija) y 50 espectros. Registra p50, p95 y p99 en frío y en caché, más la tasa de error por servicio. | `docs/verification/latency-YYYY-MM-DD.json`; README y Method citan el percentil medido. |
| 0.7 Actualizar el índice (H7) | Reconstruir el índice con las publicaciones de SPHEREx posteriores a sep 2026 y volver a precomputar R Dra. | `test_r_dra_samples_full_baseline` pasa sin tocar la aserción, o queda documentado que todavía no hay datos. |

---

## 4. Fase 1: rigor científico (4–8 semanas)

Cada experimento responde una pregunta concreta, tiene un criterio de éxito
fijado antes de correrlo y produce una conclusión que se pueda reutilizar.

### E1. ¿Qué tan exacta es la fotometría de un clic?

- **Pregunta:** ¿cuál es el sesgo y la dispersión del espectro de un clic
  comparado con 2MASS J/H/Ks y WISE W1/W2, según el brillo, el color y la densidad
  de estrellas del campo?
- **Muestra:** unas 1000 estrellas estratificadas por Ks (6–15), por color J−Ks,
  por latitud galáctica (|b| < 10° y > 30°) y por densidad de vecinos Gaia.
  Excluye variables conocidas (Gaia DR3 `phot_variable_flag`) y binarias cercanas.
- **Método:** fotometría sintética convolucionada con la respuesta real de cada
  canal (esto también cierra F6/F10), sin evaluar la ley de potencia en un solo λ.
- **Entregables:** curva de sesgo y dispersión contra Ks; magnitud de inicio de la
  saturación por detector; tabla "precisión por fuente".
- **Conclusión útil:** "Para Ks entre X e Y, el espectro de un clic reproduce
  2MASS con un sesgo de A % y una dispersión de B %." La UI lo usa para advertir
  antes del clic (H2).

### E2. ¿Están bien calibradas las barras de error?

- **Muestra:** las mismas estrellas de E1, sin las variables.
- **Método:** distribución de *pulls* (x − media) / σ entre visitas repetidas, por
  detector y por brillo. Medir la covarianza entre píxeles vecinos (F3) con campos
  vacíos.
- **Éxito:** la desviación estándar de los pulls queda entre 0,9 y 1,1. Si no,
  se publica un factor de corrección por detector y se aplica en la API.

### E3. ¿Dónde está realmente la estrella?

- **Muestra:** 100 estrellas con movimiento propio > 0,5″/año.
- **Método:** centroide medido en SPHEREx contra Gaia propagado con paralaje del
  observador. Llevar ese mismo paralaje a la fotometría forzada (cierra F9).
- **Éxito:** residuo medio < 0,05 px y sin tendencia con la fecha.

### E4. ¿Cuántas falsas alarmas produce Diff λ?

- **Método:** inyectar fuentes variables y móviles sintéticas (con el ePSF real)
  en 200 campos y medir la recuperación (curva ROC) en función de la amplitud y
  el S/N. Los mismos campos sin inyección dan la tasa de falsos positivos.
- **Conclusión útil:** "Diff λ recupera el 90 % de las variaciones mayores a X mJy
  con una falsa alarma por cada Y campos." Este texto reemplaza la advertencia
  genérica de "residuos de color".

### E5. Cometas: Q(CO₂) con incertidumbre honesta

- Inyección y recuperación de la banda de CO₂ con la misma geometría de cada
  cometa del atlas (cierra F4).
- Ajuste convolucionado con la respuesta del canal y posterior conjunta de Q,
  T_rot y la velocidad de expansión con MCMC (cierra F10). Q ∝ v deja de ser una
  nota al pie y pasa a ser parte del intervalo.
- 3I/ATLAS H₂O (S6): volver a derivarlo con el pipeline público o retirarlo del
  todo.
- **Conclusión útil:** el censo de CO₂ con intervalos comparables entre cometas.
  Es el candidato principal a una nota publicable (§6).

### E6. Asteroides: validación ciega

- Traer al repositorio los generadores de NEO (F11).
- Validación cruzada ciega en la que el estimador nunca ve el diámetro ni el
  albedo de NEOWISE (cierra F2).
- Comparar con diámetros independientes: radar, ocultaciones estelares y
  misiones espaciales (Eros, Itokawa, Bennu, Ryugu, Didymos).
- Con el índice actualizado (0.7), ampliar el catálogo de 28 objetos.
- **Éxito:** el intervalo del 68 % contiene el diámetro independiente en
  aproximadamente el 68 % de los casos.

### E7. Variabilidad: de demo a medición

- R Dra (Mira) y RW Aur con la línea de tiempo extendida de 0.7.
- Periodograma con su ventana espectral y una incertidumbre del período por
  bootstrap. Compararlo con AAVSO (R Dra) y con la literatura (RW Aur).

### E8. Reproducibilidad completa

- Pasar al repositorio, o a `pipelines/`, todo generador de un número público (F11).
- `make reproduce` regenera desde S3, verifica los hashes y compara contra los
  JSON publicados.
- `docs/audits/final-2026-11-15/recompute.py` corre en CI. Hoy da 33 PASS y
  13 NOTE; la meta es 0 NOTE sin explicación.

---

## 5. Fase 2: producto (en paralelo a la Fase 1)

| Tarea | Por qué | Terminado cuando |
|---|---|---|
| 2.1 Seguir objetos móviles en el Explorer (H6) | La API ya lo hace. Es la función que más acerca la app a su nombre. | Buscar "29P" o "Ceres" abre un campo que sigue al objeto, con ventanas de 45 días y Diff λ. E2E en producción. |
| 2.2 Aviso previo de saturación y densidad (H2) | Evitar espectros inservibles. | Antes del clic, una etiqueta "esta estrella satura en D1–D4" basada en Ks y en el umbral medido en E1. |
| 2.3 Descargar con procedencia | Que un científico pueda usar el resultado. | Botón CSV/VOTable/FITS para espectros y cuadros, con versión de calibración, `obs_id`, hash y forma de citar. |
| 2.4 API pública documentada | Otros pueden construir sobre ella. | Página `/api` con OpenAPI, límites de uso y ejemplos en Python. |
| 2.5 Citar una vista | Cada enlace compartido es reproducible. | DOI de Zenodo para cada versión y un botón "Citar esta vista" (enlace + versión de datos). |
| 2.6 Rendimiento medido | Las afirmaciones del README deben salir de mediciones. | Lighthouse móvil en CI (LCP < 1,5 s) y p95 de la API publicado desde 0.6. |
| 2.7 Accesibilidad | Público educativo. | Auditoría axe en CI con 0 violaciones graves; revisión manual con lector de pantalla. |
| 2.8 Notas de campo automáticas | Hoy un campo libre solo dice "Explore this field". | Tipo SIMBAD, magnitudes 2MASS/WISE, variabilidad Gaia y expectativa de saturación para cualquier búsqueda. |

---

## 6. Fase 3: documentación y conclusiones publicables

1. **Reorganizar la documentación.**
   - El README queda corto: qué es, capturas, enlaces y cómo correrlo.
   - Nuevo `docs/VALIDATION.md` con los resultados de E1–E8, cada uno con su
     gráfica, su número y su script.
   - `STATUS.md` y `FINDINGS.md` pasan a ser historia: se mueven a
     `docs/history/` y un `CHANGELOG.md` los reemplaza de aquí en adelante.
   - `CONTRIBUTING.md` explica cómo correr todo, la regla de no relajar umbrales
     y cómo agregar un experimento.
   - La página Method enlaza cada afirmación a su experimento.
2. **Nota técnica publicable.** El formato natural es una *Research Note of the
   AAS* (RNAAS: corta, revisada por editor, con DOI). Hay dos candidatos:
   - "Forced ePSF photometry from SPHEREx Level-2 images: accuracy against
     2MASS/WISE" (E1 + E2). Es útil para cualquiera que use datos de SPHEREx.
   - "A CO₂ census of comets from public SPHEREx spectra" (E5).
3. **Archivo citable.** Release en GitHub conectado a Zenodo, con `CITATION.cff`.

---

## 7. Fase 4: uso real (opcional, después de la Fase 1)

- Probar la app con 5–10 docentes y estudiantes de física (el perfil del jurado
  que sí entendió el proyecto). Medir si completan tres tareas: ver un movimiento
  propio, medir un espectro e interpretar un Q(CO₂).
- Escribir dos guías de clase con los objetivos precalculados, en español y en
  inglés.
- Contactar al equipo de ciencia de SPHEREx/IPAC con la nota de E1 para pedir
  retroalimentación sobre el método.

---

## 8. Orden recomendado

1. **Semana 1:** 0.1 CI, 0.2 caché de espectros, 0.3 higiene de pruebas y
   0.5 mensajes. Son baratos y quitan la mayor fricción.
2. **Semana 2:** 0.6 benchmark, 0.7 actualizar el índice y 0.4 Gaia.
3. **Semanas 3–6:** E1 y E2 (todo lo demás depende de saber cuánto vale la
   fotometría), junto con 2.1 seguir objetos móviles.
4. **Semanas 6–10:** E5 y E6, más E8, que habilita la nota RNAAS.
5. **Después:** E3, E4 y E7, el resto de la Fase 2 y la Fase 4.

**Riesgos.**
- El índice de SPHEREx puede no tener datos nuevos.
- Los generadores de la investigación pueden necesitar datos que no son públicos.
- Gaia y Horizons son servicios externos fuera de nuestro control.

Cada riesgo tiene una salida documentada: se informa, no se oculta.
