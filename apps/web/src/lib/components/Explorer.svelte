<script lang="ts">
  import LegalLinks from "#lib/components/LegalLinks.svelte";
  import ProductNav from "#lib/components/ProductNav.svelte";
  import { onMount, tick } from "svelte";
  import { wrap, proxy } from "comlink";
  import { page } from "$app/state";
  import { replaceState } from "$app/navigation";
  import { getLocale, localizeHref } from "#lib/paraglide/runtime.js";
  import * as m from "#lib/paraglide/messages.js";
  import { view } from "#lib/state/view.svelte.js";
  import { acquisitionKey, snapshot } from "#lib/state/snapshot.js";
  import {
    parseView,
    serializeView,
    nearestFrame,
    type Mode,
  } from "#lib/state/view.js";
  import type {
    Frame,
    Header,
    Stack,
    Manifest,
    GaiaStar,
    SpectrumPoint,
  } from "#lib/data/types.js";
  import type { StackService } from "#lib/workers/stack.worker.js";
  import SpxViewer from "./SpxViewer.svelte";
  import Timeline from "./Timeline.svelte";
  import ModeSwitch from "./ModeSwitch.svelte";
  import FieldNotes from "./FieldNotes.svelte";
  import SpectrumExportActions from "./SpectrumExportActions.svelte";
  import type { SpectrumExportProvenance } from "#lib/data/spectrumExport.js";
  import SpectrumPlot from "./SpectrumPlot.svelte";
  import AladinView from "./AladinView.svelte";
  import Inspector from "./Inspector.svelte";
  import LayerTree from "./LayerTree.svelte";
  import Onboarding from "./Onboarding.svelte";
  import Starfield from "./Starfield.svelte";
  import { channels, nearestChannel } from "#lib/astro/hips.js";
  import { spectrumPosition } from "#lib/astro/spectrum-position.js";
  import { comparisonPair } from "#lib/astro/comparison.js";
  import { referenceCounterpart } from "#lib/astro/gaia-target.js";

  let { embed = false }: { embed?: boolean } = $props();
  const targets = [
    { slug: "barnard", name: "Barnard’s Star" },
    { slug: "eps-indi-b", name: "ε Indi B" },
    { slug: "wise-0855", name: "WISE 0855−0714" },
    { slug: "rw-aur", name: "RW Aurigae" },
    { slug: "r-dra", name: "R Draconis" },
  ];
  let ready = $state(false),
    manifest = $state.raw<Manifest>(),
    base = $state.raw<Stack>(),
    diff = $state.raw<Stack>();
  let gaia = $state.raw<GaiaStar[]>([]),
    spectrum = $state.raw<SpectrumPoint[]>([]);
  let index = $state(0),
    a = $state(0),
    b = $state(0),
    playing = $state(false),
    speed = $state(4),
    blend = $state(0);
  let error = $state(""),
    diffError = $state(""),
    gaiaState = $state<"loading" | "ready" | "failed">("loading"),
    gaiaRetry = $state(0),
    retry = $state(0),
    copied = $state(false),
    search = $state(""),
    searchError = $state(false), copyFailed = $state(false);
  let shareLink = $state(""),
    selected = $state<[number, number]>(),
    livePoints = $state.raw<SpectrumPoint[]>([]),
    spectrumStatus = $state(""),
    spectrumDetail = $state(""),
    spectrumDataVersion = $state(""),
    spectrumDate = $state(""),
    spectrumCoords = $state<[number, number] | undefined>(undefined),
    spectrumSection = $state<HTMLElement | undefined>(),
    movingLink = $state<{ href: string; label: string } | null>(null);
  let remoteName = $state(""),
    searchMessage = $state("");
  type TrackWindow = {
    t0: number;
    t1: number;
    start: string;
    end: string;
    exposures: number;
    detectors: number[];
    ra?: number;
    dec?: number;
  };
  let trackWindows = $state.raw<TrackWindow[]>([]),
    trackLoading = $state(false),
    trackError = $state(""),
    trackRetry = $state(0);
  const trackWindowIndex = $derived(
    trackWindows.findIndex(
      (w) =>
        view.t0 !== undefined &&
        view.t1 !== undefined &&
        Math.abs(w.t0 - view.t0) < 0.05 &&
        Math.abs(w.t1 - view.t1) < 0.05,
    ),
  );
  const mjdIso = (mjd: number) => new Date((mjd - 40587) * 86400000).toISOString().slice(0, 10);
  function fallbackTrackWindows(): TrackWindow[] {
    const out: TrackWindow[] = [];
    for (let t0 = 60789.5; t0 < 61340.0; t0 += 45) {
      const t1 = Math.min(61340.5, t0 + 45);
      out.push({ t0, t1, start: mjdIso(t0), end: mjdIso(t1), exposures: 0, detectors: [] });
    }
    return out;
  }
  function selectTrackWindow(w: TrackWindow) {
    view.t0 = w.t0;
    view.t1 = w.t1;
    if (w.ra !== undefined) view.ra = w.ra;
    if (w.dec !== undefined) view.dec = w.dec;
    view.t = undefined;
    view.a = undefined;
    view.b = undefined;
    playing = false;
    if (w.detectors.length && !w.detectors.includes(view.det)) {
      view.det = w.detectors[w.detectors.length - 1];
    }
  }
  const apiBase =
    import.meta.env.VITE_API_BASE || "https://api.breathingcomets.org";
  let spectrumAbort: AbortController | undefined;
  let searchAbort: AbortController | undefined;
  let resolving = $state(false), loadedKey = $state("");
  let viewer = $state<SpxViewer>();
  const requestedKey = $derived(acquisitionKey(view));
  const canShare = $derived(ready && !resolving && loadedKey === requestedKey && !!base?.frames.length && !!manifest && !error);
  let hipsFrame = $state(0),
    jplStatus = $state("");
  const twomassOpacity = $derived(
    Math.max(
      0,
      Math.min(
        1,
        Number(
          view.layers
            .find((layer) => layer.startsWith("2mass:"))
            ?.split(":")[1],
        ) || 0,
      ),
    ),
  );
  let tourOpen = $state(false),
    wantTour = $state(false), guideOpen = $state(false), tourOffer = $state(false);
  let urlTimer: ReturnType<typeof setTimeout> | undefined;
  const active = $derived(view.mode === "diff" ? diff : base);
  const shownIndex = $derived(
    Math.min(
      view.mode === "blink" ? (blend >= 0.5 ? b : a) : index,
      Math.max(0, (active?.frames.length ?? 1) - 1),
    ),
  );
  const current = $derived(
    active?.header.frames[shownIndex] ?? base?.header.frames[shownIndex],
  );
  const frameHeader = $derived(base?.header);
  let jplObjects = $state.raw<
    Record<
      string,
      { name: string; ra: number; dec: number; vmag: number | null }[]
    >
  >({});
  const knownForFrame = $derived.by(() => {
    if (!current || !view.layers.includes("jpl")) return [];
    const keys = Object.keys(jplObjects);
    if (!keys.length) return [];
    const closest = keys.reduce((a, b) =>
      Math.abs(Number(a) - current!.mjd) < Math.abs(Number(b) - current!.mjd)
        ? a
        : b,
    );
    return Math.abs(Number(closest) - current.mjd) < 1e-5
      ? jplObjects[closest]
      : [];
  });
  const star = $derived(manifest?.slug
    ? gaia.find(s => s.source_id === manifest?.gaia_target_id)
    : manifest ? referenceCounterpart(gaia, manifest.ra, manifest.dec) : undefined);
  const gaiaUrl = $derived(manifest ? (manifest.track ? "" : manifest.slug
    ? `/data/targets/${encodeURIComponent(manifest.slug)}/${manifest.gaia}`
    : manifest.gaia) : "");
  const availableDiff = $derived(
    view.mode !== "diff" || !!diff?.header.frames[shownIndex]?.diff_available,
  );
  const guide = $derived(manifest?.track
    ? [m.guide_moving_title, m.guide_moving_body]
    : ({
      barnard: [m.guide_barnard_title, m.guide_barnard_body],
      "eps-indi-b": [m.guide_eps_title, m.guide_eps_body],
      "wise-0855": [m.guide_wise_title, m.guide_wise_body],
      "rw-aur": [m.guide_rw_title, m.guide_rw_body],
      "r-dra": [m.guide_r_dra_title, m.guide_r_dra_body],
    } as Record<string, (() => string)[]>)[manifest?.slug ?? ""] ?? [m.guide_free_title, m.guide_free_body]);
  const nextDiff = $derived(diff?.header.frames.findIndex((f, i) => i < (diff?.frames.length ?? 0) && f.diff_available) ?? -1);
  const languageHref = $derived.by(() => {
    const locale = getLocale() === "en" ? "es" : "en";
    const state = canShare && manifest && base ? snapshot(view, manifest, base, index, a, b) : view;
    return localizeHref("/explore?" + serializeView({...state, lang: locale}), { locale });
  });

  // ?tour=1 opens the guided tour as soon as the plate, timeline and notes exist.
  $effect(() => {
    if (wantTour && base?.frames.length && manifest && !embed) {
      wantTour = false;
      tourOpen = true;
    }
  });

  onMount(() => {
    const language = page.url.searchParams.get("lang");
    if ((language === "en" || language === "es") && language !== getLocale()) {
      location.replace(
        localizeHref(page.url.pathname + page.url.search, { locale: language }),
      );
      return;
    }
    Object.assign(view, parseView(page.url.searchParams));
    if (view.name) remoteName = view.name;
    view.lang = getLocale();
    guideOpen = matchMedia("(min-width:768px)").matches;
    wantTour = page.url.searchParams.get("tour") === "1";
    hipsFrame = nearestChannel(view.ch);
    if (!page.url.searchParams.has("det") && view.target)
      view.det = view.target === "barnard" ? 4 : 6;
    ready = true;
    const pop = () => {
      Object.assign(view, parseView(new URL(location.href).searchParams));
      index = nearestFrame(base?.header.frames.map((f) => f.mjd) ?? [], view.t);
      playing = false;
    };
    window.addEventListener("popstate", pop);
    return () => {
      window.removeEventListener("popstate", pop);
      clearTimeout(urlTimer);
      spectrumAbort?.abort();
      searchAbort?.abort();
    };
  });
  function writeUrl(immediate = false) {
    clearTimeout(urlTimer);
    const write = () => {
      if (!canShare || !base || !manifest) return;
      const state = snapshot(view, manifest, base, index, a, b);
      Object.assign(view, state, {lang: getLocale()});
      const url = new URL(location.href);
      url.search = serializeView({...state, lang: getLocale()}).toString();
      replaceState(url, {});
      shareLink = url.href;
    };
    if (immediate) write();
    else urlTimer = setTimeout(write, 150);
  }
  $effect(() => {
    if (!ready || !view.track || view.target) {
      trackWindows = [];
      trackLoading = false;
      trackError = "";
      return;
    }
    const track = view.track,
      label = remoteName || view.name || track,
      attempt = trackRetry;
    void attempt;
    const abort = new AbortController();
    trackLoading = true;
    trackError = "";
    fetch(`${apiBase}/v1/track-windows?${new URLSearchParams({ track })}`, { signal: abort.signal })
      .then(async (r) => {
        if (r.status === 404) return { windows: fallbackTrackWindows() };
        if (!r.ok) throw Error(`HTTP ${r.status}`);
        return (await r.json()) as { windows: TrackWindow[] };
      })
      .then((data) => {
        if (abort.signal.aborted) return;
        const windows = data.windows ?? [];
        trackWindows = windows;
        if (!windows.length) {
          trackError = m.track_no_coverage({ name: label });
          return;
        }
        const matches =
          view.t0 !== undefined &&
          view.t1 !== undefined &&
          windows.some((w) => Math.abs(w.t0 - view.t0!) < 0.05 && Math.abs(w.t1 - view.t1!) < 0.05);
        if (!matches) selectTrackWindow(windows[windows.length - 1]);
      })
      .catch(() => {
        if (!abort.signal.aborted) trackError = m.track_windows_error({ name: label });
      })
      .finally(() => {
        if (!abort.signal.aborted) trackLoading = false;
      });
    return () => abort.abort();
  });
  $effect(() => {
    if (!ready) return;
    const slug = view.target,
      det = view.det,
      track = slug ? undefined : view.track,
      t0 = slug ? undefined : view.t0,
      t1 = slug ? undefined : view.t1,
      attempt = retry;
    const key = requestedKey;
    const ra = slug ? 0 : view.ra,
      dec = slug ? 0 : view.dec,
      fov = slug ? 0.25 : view.fov;
    void attempt;
    const abort = new AbortController();
    let worker: Worker | undefined,
      alive = true;
    spectrumAbort?.abort();
    loadedKey = "";
    shareLink = "";
    copied = false;
    copyFailed = false;
    base = undefined;
    diff = undefined;
    spectrum = [];
    error = "";
    diffError = "";
    manifest = undefined;
    playing = false;
    selected = undefined;
    livePoints = [];
    spectrumStatus = "";
    spectrumDetail = "";
    jplObjects = {};
    if (track && (t0 === undefined || t1 === undefined)) return;
    const root = `/data/targets/${encodeURIComponent(slug)}/`;
    (async () => {
      let data: Manifest;
      if (slug) {
        const response = await fetch(root + "manifest.json", {
          signal: abort.signal,
        });
        if (!response.ok) throw Error(`Manifest HTTP ${response.status}`);
        data = await response.json();
      } else {
        const stackParams = new URLSearchParams({
          ra: String(ra),
          dec: String(dec),
          fov: String(fov),
          det: String(det),
          max_frames: "80",
        });
        if (track && t0 !== undefined && t1 !== undefined) {
          stackParams.set("track", track);
          stackParams.set("t0", String(t0));
          stackParams.set("t1", String(t1));
        }
        data = {
          slug: "",
          name: remoteName || view.name || m.selected_field(),
          ra,
          dec,
          fov_deg: fov,
          default_det: det,
          default_mode: "epoch",
          ...(track ? { track } : {}),
          stacks: {
            [String(det)]: `${apiBase}/v1/stack?${stackParams}`,
          },
          diff: {},
          gaia: track ? "" : `${apiBase}/v1/gaia?${new URLSearchParams({ ra: String(ra), dec: String(dec), radius: String(Math.min(0.5, fov)) })}`,
          field_notes: [],
          caveat: m.free_caveat(),
        };
      }
      if (!alive) return;
      manifest = data;
      if (!data.stacks[String(det)]) throw Error("Detector unavailable");
      if (slug)
        fetch(`/data/targets/${encodeURIComponent(slug)}.json`, {
          signal: abort.signal,
        })
          .then((r) => r.json())
          .then((d) => {
            if (alive) spectrum = d.spectrum ?? [];
          })
          .catch(() => {});
      worker = new Worker(
        new URL("../workers/stack.worker.ts", import.meta.url),
        { type: "module" },
      );
      const remote = wrap<StackService>(worker);
      let desired = 0;
      await remote.load(
        slug ? root + data.stacks[String(det)] : data.stacks[String(det)],
        proxy((header: Header) => {
          if (!alive) return;
          desired =
            view.mode === "cube" && view.ch !== undefined
              ? nearestFrame(
                  header.frames.map((f) => f.lam_um),
                  view.ch,
                )
              : nearestFrame(
                  header.frames.map((f) => f.mjd),
                  view.t,
                );
          if (view.mode !== "cube")
            hipsFrame = nearestChannel(header.frames[desired]?.lam_um);
          a = nearestFrame(
            header.frames.map((f) => f.mjd),
            view.a,
          );
          b =
            view.b === undefined
              ? header.frames.length - 1
              : nearestFrame(
                  header.frames.map((f) => f.mjd),
                  view.b,
                );
          index = 0;
          blend = 0;
          base = { header, frames: [] };
        }),
        proxy((frame: Frame, i: number) => {
          if (!alive || !base) return;
          base = { header: base.header, frames: [...base.frames, frame] };
          index = Math.min(desired, i);
        }),
      );
      if (alive) {
        loadedKey = key;
        writeUrl(true);
      }
    })().catch((e) => {
      if (alive && !abort.signal.aborted) error = String(e);
    });
    return () => {
      alive = false;
      abort.abort();
      worker?.terminate();
    };
  });
  // Catalog recovery must not reacquire the image stack or reset the timeline.
  $effect(() => {
    const url = gaiaUrl, attempt = gaiaRetry;
    void attempt;
    gaia = [];
    gaiaState = "loading";
    if (!url) return;
    const abort = new AbortController();
    fetch(url, {signal: abort.signal})
      .then(r => {
        if (!r.ok) throw Error(`Gaia HTTP ${r.status}`);
        return r.json();
      })
      .then((list: GaiaStar[]) => {
        if (abort.signal.aborted) return;
        if (!Array.isArray(list)) throw Error("Invalid Gaia catalog");
        gaia = list;
        gaiaState = "ready";
      }).catch(() => {
        if (!abort.signal.aborted) gaiaState = "failed";
      });
    return () => abort.abort();
  });
  $effect(() => {
    if (view.mode !== "diff" || !manifest) return;
    const diffParams = new URLSearchParams({
      ra: String(manifest.ra),
      dec: String(manifest.dec),
      fov: String(manifest.fov_deg),
      det: String(view.det),
      max_frames: "80",
    });
    if (manifest.track && view.t0 !== undefined && view.t1 !== undefined) {
      diffParams.set("track", manifest.track);
      diffParams.set("t0", String(view.t0));
      diffParams.set("t1", String(view.t1));
    }
    const root = manifest.slug ? `/data/targets/${manifest.slug}/` : "",
      filename = manifest.slug
        ? manifest.diff[String(view.det)]
        : `${apiBase}/v1/diff?${diffParams}`;
    if (!filename) {
      diffError = m.diff_detector();
      return;
    }
    const worker = new Worker(
      new URL("../workers/stack.worker.ts", import.meta.url),
      { type: "module" },
    );
    let alive = true;
    wrap<StackService>(worker)
      .load(
        root + filename,
        proxy((header: Header) => {
          if (alive) diff = { header, frames: [] };
        }),
        proxy((frame: Frame) => {
          if (alive && diff)
            diff = { header: diff.header, frames: [...diff.frames, frame] };
        }),
      )
      .catch((e) => {
        if (alive) diffError = String(e);
      });
    return () => {
      alive = false;
      worker.terminate();
    };
  });
  $effect(() => {
    if (!playing || !base?.frames.length) return;
    const count = base.frames.length,
      mode = view.mode,
      fps = speed,
      reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let id = 0,
      start = 0,
      last = 0;
    function tick(time: number) {
      if (!start) start = time;
      if (mode === "blink") {
        const phase = (time - start) % 1000;
        const target = phase >= 500 ? 1 : 0;
        const elapsed = phase % 500;
        blend = reduced
          ? target
          : target
            ? Math.min(1, elapsed / 80)
            : 1 - Math.min(1, elapsed / 80);
      } else if (time - last >= 1000 / fps) {
        index = (index + 1) % count;
        last = time;
      }
      id = requestAnimationFrame(tick);
    }
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  });
  function setLayer(key: string, enabled: boolean) {
    view.layers = enabled
      ? [...new Set([...view.layers, key])]
      : view.layers.filter((layer) => layer !== key);
    writeUrl();
  }
  function setOpacity(value: number, commit: boolean) {
    view.layers = view.layers.filter((layer) => !layer.startsWith("2mass:"));
    if (value > 0) view.layers.push(`2mass:${value.toFixed(2)}`);
    if (commit) writeUrl();
  }
  function switchUi(ui: "story" | "lab") {
    view.ui = ui;
    if (ui === "story" && view.mode === "cube") view.mode = "epoch";
    if (ui === "lab") hipsFrame = nearestChannel(current?.lam_um);
    writeUrl();
  }
  function channelChanged() {
    const channel = channels[hipsFrame];
    if (!channel) return;
    view.mode = "cube";
    view.ch = channel.wavelength_um;
    playing = false;
    if (view.det !== channel.detector) {
      view.t = undefined;
      view.det = channel.detector;
    } else if (base) {
      index = nearestFrame(
        base.header.frames.map((f) => f.lam_um),
        view.ch,
      );
    }
    writeUrl();
  }
  function referenceMoved(ra: number, dec: number, fov?: number) {
    view.ra = ((ra % 360) + 360) % 360;
    view.dec = dec;
    if (fov !== undefined) view.fov = fov;
    view.target = "";
    view.track = undefined;
    view.name = undefined;
    view.t0 = undefined;
    view.t1 = undefined;
    view.t = undefined;
    view.a = undefined;
    view.b = undefined;
    remoteName = m.selected_field();
    playing = false;
  }
  $effect(() => {
    if (!ready || !view.layers.includes("jpl") || !manifest || !frameHeader)
      return;
    const controller = new AbortController();
    jplStatus = m.jpl_pending();
    const query = new URLSearchParams({
      ra: String(manifest.ra),
      dec: String(manifest.dec),
      fov: String(manifest.fov_deg),
      mjd: frameHeader.frames
        .slice(0, 40)
        .map((frame) => frame.mjd.toFixed(6))
        .join(","),
    });
    fetch(`${apiBase}/v1/known?${query}`, { signal: controller.signal })
      .then((r) => r.json().then((body) => ({ ok: r.ok, body })))
      .then((result) => {
        if (controller.signal.aborted) return;
        if (result.ok) jplObjects = result.body;
        jplStatus = result.ok
          ? m.jpl_geocentric()
          : result.body.error?.code === "CATALOG_PENDING"
            ? m.jpl_pending()
            : m.jpl_unavailable();
      })
      .catch(() => {
        if (!controller.signal.aborted) jplStatus = m.jpl_unavailable();
      });
    return () => controller.abort();
  });
  function dismissTourOffer() {
    tourOffer = false;
    try {localStorage.setItem("bc.tour.v1", "dismissed");} catch { /* Optional preference. */ }
  }
  function modeChange(value: string) {
    view.mode = value as Mode;
    playing = false;
    blend = 0;
    writeUrl();
  }
  function choose(slug: string) {
    if (!targets.some((t) => t.slug === slug)) return;
    searchAbort?.abort();
    resolving = false;
    view.target = slug;
    view.track = undefined;
    view.name = undefined;
    view.t0 = undefined;
    view.t1 = undefined;
    view.det = slug === "barnard" ? 4 : 6;
    view.mode = "epoch";
    view.t = undefined;
    view.a = undefined;
    view.b = undefined;
    search = "";
    searchError = false;
  }
  const cometPages: Record<string, string> = { "29P": "29p-schwassmann-wachmann", "2025 N1": "3i-atlas", "3I": "3i-atlas" };
  function cometSlug(result: { name?: string; track?: string }) {
    for (const text of [result.track ?? "", result.name ?? ""]) {
      for (const [key, slug] of Object.entries(cometPages)) {
        if (new RegExp(`(^|[^0-9A-Z])${key.replace(" ", "\\s+")}([^0-9A-Z]|$)`, "i").test(text)) return slug;
      }
    }
    return "";
  }
  async function submitSearch(e: SubmitEvent) {
    e.preventDefault();
    searchAbort?.abort();
    resolving = false;
    const normalizeLocal = (s: string) => s.toLowerCase().replace(/[’']/g, "'").normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
    const query = search.trim(),
      q = normalizeLocal(query),
      target = targets.find(
        (t) => t.slug === q || normalizeLocal(t.name).includes(q),
      );
    if (target && q) {
      choose(target.slug);
      return;
    }
    if (!query) return;
    const abort = new AbortController();
    searchAbort = abort;
    resolving = true;
    searchError = true;
    movingLink = null;
    searchMessage = m.resolving();
    try {
      const response = await fetch(
        `${apiBase}/v1/resolve?${new URLSearchParams({ q: query })}`,
        {signal: abort.signal},
      );
      if (!response.ok) throw Error();
      const result = await response.json();
      if (abort.signal.aborted) return;
      if (result.slug) {
        choose(result.slug);
        return;
      }
      if (result.kind === "moving") {
        const slug = cometSlug(result);
        movingLink = slug
          ? { href: localizeHref(`/comets/${slug}`), label: m.moving_open_detail({ name: result.name }) }
          : /^(?:[CPDI]\/|\d+[PI](?:\/|\b))/.test(result.name ?? "")
            ? { href: localizeHref("/comets"), label: m.moving_open_atlas() }
            : { href: localizeHref("/neo"), label: m.moving_open_neo() };
        searchMessage = m.moving_named({ name: result.name });
        remoteName = result.name;
        trackWindows = [];
        trackError = "";
        view.target = "";
        view.track = result.track;
        view.name = result.name;
        view.ra = result.ra;
        view.dec = result.dec;
        view.t0 = undefined;
        view.t1 = undefined;
        view.mode = "epoch";
        view.t = undefined;
        view.a = undefined;
        view.b = undefined;
        return;
      }
      remoteName = result.source === "SIMBAD" ? query : result.name;
      trackWindows = [];
      trackError = "";
      view.ra = result.ra;
      view.dec = result.dec;
      view.target = "";
      view.track = undefined;
      view.name = undefined;
      view.t0 = undefined;
      view.t1 = undefined;
      view.mode = "epoch";
      view.t = undefined;
      view.a = undefined;
      view.b = undefined;
      searchError = false;
    } catch {
      if (!abort.signal.aborted) searchMessage = m.resolve_unavailable();
    } finally {
      if (!abort.signal.aborted) resolving = false;
    }
  }
  async function compare() {
    if (!base) return;
    view.mode = "blink";
    [a, b] = comparisonPair(base.header.frames.slice(0, base.frames.length));
    blend = 0;
    playing = true;
    writeUrl();
    await tick();
    viewer?.focusComparison(a, b);
  }
  async function share() {
    if (!canShare) return;
    writeUrl(true);
    copyFailed = false;
    try {
      await navigator.clipboard.writeText(shareLink);
      copied = true;
      setTimeout(() => (copied = false), 2500);
    } catch {
      copied = false;
      copyFailed = true;
    }
  }
  async function revealSpectrum() {
    if (view.ui === "lab") return;
    await tick();
    const box = spectrumSection?.getBoundingClientRect();
    if (!spectrumSection || !box || box.top < innerHeight - 120) return;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    spectrumSection.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }
  async function pick(ra: number, dec: number) {
    spectrumAbort?.abort();
    const abort = new AbortController();
    spectrumAbort = abort;
    selected = [ra, dec];
    void revealSpectrum();
    const position = spectrumPosition(ra, dec, current?.mjd ?? 61041, gaia, manifest);
    const note = position.source ? m.spectrum_tracks({source: position.source}) : '';
    const status = (text: string) => { spectrumStatus = note ? text + ' · ' + note : text; };
    livePoints = [];
    spectrumDetail = "";
    spectrumDataVersion = "";
    spectrumDate = new Date().toISOString();
    spectrumCoords = [position.ra, position.dec];
    status(m.getting_spectrum());
    const points: SpectrumPoint[] = [];
    let rejected = 0,
      lastUpdate = 0;
    // Rejected exposures grouped by the reason the API states, so an empty spectrum explains itself.
    const reasons = { pixels: 0, edge: 0, other: 0 };
    const explain = () => {
      const parts = [];
      if (reasons.pixels) parts.push(m.spectrum_reason_pixels({ n: String(reasons.pixels) }));
      if (reasons.edge) parts.push(m.spectrum_reason_edge({ n: String(reasons.edge) }));
      if (reasons.other) parts.push(m.spectrum_reason_other({ n: String(reasons.other) }));
      const saturated = points.filter((p) => p.sat).length;
      if (saturated && saturated >= points.length / 2)
        parts.unshift(m.spectrum_mostly_saturated({ n: String(saturated), count: String(points.length) }));
      spectrumDetail = parts.join(" · ");
    };
    try {
      const response = await fetch(
        `${apiBase}/v1/spectrum?${new URLSearchParams({ ra: position.ra.toFixed(6), dec: position.dec.toFixed(6) })}`,
        { signal: abort.signal },
      );
      if (!response.ok || !response.body) throw Error();
      spectrumDataVersion = response.headers.get("X-SPX-Data-Version") ?? "";
      const reader = response.body
        .pipeThrough(new TextDecoderStream())
        .getReader();
      let pending = "";
      function accept(line: string) {
        if (!line.trim()) return;
        const item = JSON.parse(line);
        if (
          "flux_mjy" in item &&
          Number.isFinite(item.flux_mjy) &&
          Number.isFinite(item.err_mjy)
        ) {
          points.push({
            lam: item.lam_um,
            bw: item.bw_um,
            f: item.flux_mjy,
            e: item.err_mjy,
            sat: item.sat,
            mjd: item.mjd,
            obs_id: item.obs_id,
            det: item.det,
            s3_key: item.s3_key,
          });
        } else if (item.error) {
          rejected++;
          const message = String(item.error.message ?? "");
          if (/valid pixels/i.test(message)) reasons.pixels++;
          else if (/edge|interior/i.test(message)) reasons.edge++;
          else reasons.other++;
        }
        if (performance.now() - lastUpdate > 100 || item.type === "complete") {
          livePoints = [...points];
          status(m.spectrum_count({
            count: String(points.length),
            rejected: String(rejected),
          }));
          lastUpdate = performance.now();
        }
      }
      for (;;) {
        const chunk = await reader.read();
        if (chunk.done) break;
        pending += chunk.value;
        const lines = pending.split("\n");
        pending = lines.pop()!;
        for (const line of lines) accept(line);
      }
      if (pending.trim()) accept(pending);
      livePoints = [...points];
      explain();
      status(points.length
        ? m.spectrum_count({
            count: String(points.length),
            rejected: String(rejected),
          })
        : m.spectrum_unavailable());
    } catch {
      if (!abort.signal.aborted) status(m.spectrum_unavailable());
    }
  }
</script>

<svelte:head
  ><title>{manifest?.name ?? "Explore"} · Breathing Comets</title><meta
    name="description"
    content={m.explorer_description()}
  /></svelte:head
>

<div class="space" class:embed>
{#if !embed}<Starfield fixed count={90} constellations={false} seed={41} />
  <header class="site-header product-header">
    <a class="brand" href={localizeHref("/")}>BREATHING COMETS</a>
    <div class="product-navigation"><ProductNav active="explore" /></div>
    <nav class="header-actions" aria-label={m.share()}>
      <a href={languageHref} data-sveltekit-reload aria-label={`${getLocale() === "en" ? "ES" : "EN"} · ${m.language()}`}
        >{getLocale() === "en" ? "ES" : "EN"}</a
      ><button onclick={share} disabled={!canShare} data-testid="share-view">{copied ? m.copied() : m.share()} ↗</button>
    </nav>
  </header>{/if}
<main class:embedded={embed} class:lab={view.ui === "lab"}>
  {#if !embed}<div class="workspace-controls">
      <div class="ui-switch" role="group" aria-label={m.workspace_mode()}>
        <button
          aria-pressed={view.ui === "story"}
          onclick={() => switchUi("story")}>{m.story()}</button
        ><button
          aria-pressed={view.ui === "lab"}
          onclick={() => switchUi("lab")}>{m.lab()}</button
        >
      </div>
      <button
        class="tour-btn"
        onclick={() => (tourOpen = true)}
        data-testid="tour-open"
        ><span class="long">{m.tour_open()}</span><span class="short" aria-hidden="true">?</span></button
      >
      {#if tourOffer && !tourOpen}<aside class="tour-invite" aria-label={m.tour_nudge_title()}>
          <p>{m.tour_nudge_title()}</p>
          <button class="primary" onclick={() => {tourOffer = false; tourOpen = true;}}>{m.tour_start()}</button>
          <button onclick={dismissTourOffer}>{m.tour_not_now()}</button>
        </aside>{/if}
    </div>{/if}
  {#if !embed}<section class="search-section">
      <form onsubmit={submitSearch}>
        <label class="sr-only" for="sky-search">{m.search_sky()}</label><input
          id="sky-search"
          type="search"
          list="target-list"
          bind:value={search}
          placeholder={m.search_sky()}
          autocomplete="off"
        /><datalist id="target-list"
          >{#each targets as target}<option value={target.name}
            ></option>{/each}</datalist
        ><button class="primary" aria-label={m.search_submit()}>{m.search_submit()} →</button>
      </form>
      {#if searchError}<p role="status" class="mono">
          {searchMessage || m.no_target()}
          {#if movingLink}<a class="moving-link" href={movingLink.href} data-testid="moving-link">{movingLink.label} →</a>{/if}
        </p>{/if}
      <div class="target-links">
        {#each targets as target}<button
            class:chosen={view.target === target.slug}
            aria-pressed={view.target === target.slug}
            onclick={() => choose(target.slug)}>{target.name}</button
          >{/each}
      </div>
    </section>{/if}
  <div class="explorer-grid">
    <section class="observation">
      {#if !embed && manifest && view.ui === "story"}<details class="observation-guide" bind:open={guideOpen} data-testid="observation-guide">
          <summary><h1><span class="eyebrow mono">{m.guide_label()}</span>{guide[0]()}</h1></summary>
          <p>{guide[1]()}</p>
          <div class="guide-actions">
            <button onclick={compare} disabled={!canShare}>{m.guide_compare()} <span aria-hidden="true">↔</span></button>
            <button onclick={() => modeChange("diff")} disabled={!canShare}>{m.guide_diff()}</button>
          </div>
        </details>{/if}
      {#if view.ui === "lab"}<details class="lab-layers">
          <summary>{m.layers()} <span>{m.layers_hint()}</span></summary>
          <LayerTree
            detector={view.det}
            layers={view.layers}
            twomass={twomassOpacity}
            onchange={setLayer}
            onopacity={setOpacity}
          />
        </details>{/if}
      {#if view.track && !view.target}
        <div class="track-controls" data-testid="track-controls">
          <span class="track-badge mono">{m.track_badge()}</span>
          {#if trackWindows.length}
            <div class="track-window-row">
              <button
                type="button"
                data-testid="track-prev"
                disabled={trackLoading || trackWindowIndex <= 0}
                onclick={() => trackWindowIndex > 0 && selectTrackWindow(trackWindows[trackWindowIndex - 1])}
              >{m.track_prev()}</button>
              <label class="mono">
                {m.track_window()}
                <select
                  aria-label={m.track_window()}
                  data-testid="track-window-select"
                  value={trackWindowIndex >= 0 ? String(trackWindowIndex) : ""}
                  onchange={(e) => {
                    const idx = Number(e.currentTarget.value);
                    if (Number.isInteger(idx) && trackWindows[idx]) selectTrackWindow(trackWindows[idx]);
                  }}
                >
                  {#each trackWindows as w, i (w.t0 + "-" + w.t1)}
                    <option value={String(i)}>
                      {w.exposures
                        ? m.track_window_option({ start: w.start, end: w.end, n: String(w.exposures), dets: w.detectors.join(",") })
                        : m.track_window_fallback({ start: w.start, end: w.end })}
                    </option>
                  {/each}
                </select>
              </label>
              <button
                type="button"
                data-testid="track-next"
                disabled={trackLoading || trackWindowIndex < 0 || trackWindowIndex >= trackWindows.length - 1}
                onclick={() => trackWindowIndex >= 0 && trackWindowIndex < trackWindows.length - 1 && selectTrackWindow(trackWindows[trackWindowIndex + 1])}
              >{m.track_next()}</button>
            </div>
          {:else if trackLoading}
            <span class="mono" role="status">{m.track_loading({ name: remoteName || view.name || view.track })}</span>
          {/if}
        </div>
      {/if}
      <div class="toolbar">
        <ModeSwitch
          value={view.mode}
          onchange={modeChange}
          showCube={view.ui === "lab"}
        /><label class="mono"
          >{m.detector()}
          <select
            aria-label={m.detector()}
            bind:value={view.det}
            onchange={() => {
              view.t = undefined;
              playing = false;
            }}
            >{#each [1, 2, 3, 4, 5, 6] as det}<option value={det}>D{det}</option
              >{/each}</select
          ></label
        ><label class="gaia-toggle mono"
          ><input
            type="checkbox"
            checked={view.layers.includes("gaia")}
            onchange={(e) => {
              setLayer("gaia", e.currentTarget.checked);
            }}
          /> Gaia</label
        >
      </div>
      {#if active && manifest && active.frames.length && availableDiff}
        {#key `${manifest.slug}/${view.det}/${view.mode === "diff"}`}<SpxViewer
            bind:this={viewer}
            stack={active}
            {index}
            {a}
            {b}
            mode={view.mode}
            {blend}
            {manifest}
            {star}
            showGaia={view.layers.includes("gaia")}
            showGrid={view.layers.includes("grid")}
            showFlags={view.layers.includes("flags")}
            knownObjects={knownForFrame}
            onpick={pick}
          />{/key}
      {:else}<div class="empty-plate" role="status">
          <span class="mono"
            >{trackError
              ? trackError
              : trackLoading
                ? m.track_loading({ name: remoteName || view.name || view.track || "" })
                : error
                  ? m.load_failed()
                  : diffError ||
                    (view.mode === "diff" && !diff?.frames.length ? m.diff_loading() : !availableDiff ? m.diff_unavailable() : view.track ? m.track_stack_loading({ name: remoteName || view.name || view.track }) : m.loading())}</span
          >{#if trackError}<button onclick={() => trackRetry++}>{m.retry()}</button>
          {:else if error}<button onclick={() => retry++}>{m.retry()}</button><small
              >{error}</small
            >{/if}
          {#if view.mode === "diff" && !error}<div class="empty-actions">
              {#if nextDiff >= 0}<button onclick={() => {index = nextDiff; writeUrl();}}>{m.diff_next()}</button>{/if}
              <button onclick={() => modeChange("epoch")}>{m.return_epoch()}</button>
            </div>{/if}
        </div>{/if}
      {#if base && base.frames.length}
        <Timeline
          frames={base.header.frames}
          bind:index
          loaded={base.frames.length}
          {playing}
          bind:speed
          ontoggle={() => (playing = !playing)}
          onmanual={() => (playing = false)}
          oncommit={() => writeUrl()}
        />
        {#if view.mode === "blink"}<div class="compare-dates">
            <label
              >{m.date_a()}<select
                aria-label={m.date_a()}
                bind:value={a}
                onchange={() => writeUrl()}
                >{#each base.header.frames.slice(0, base.frames.length) as frame, i}<option
                    value={i}
                    >{frame.date.slice(0, 10)} · {frame.lam_um.toFixed(3)} µm</option
                  >{/each}</select
              ></label
            ><span>↔</span><label
              >{m.date_b()}<select
                aria-label={m.date_b()}
                bind:value={b}
                onchange={() => writeUrl()}
                >{#each base.header.frames.slice(0, base.frames.length) as frame, i}<option
                    value={i}
                    >{frame.date.slice(0, 10)} · {frame.lam_um.toFixed(3)} µm</option
                  >{/each}</select
              ></label
            >
          </div><p class="comparison-note">{m.compare_color_note()}</p>{/if}
        <div class="metadata mono" data-testid="frame-metadata">
          <span
            >D{view.det} · {current?.lam_um.toFixed(3)} µm · {current?.date
              .replace("T", " ")
              .slice(0, 19)} UTC</span
          ><span
            >MJD {current?.mjd.toFixed(3)} · {m.visit()}
            {(current?.visit ?? 0) + 1} · {m.frame()}
            {shownIndex + 1}/{base.header.frames.length}</span
          >
        </div>
        <details class="observation-details"><summary>{m.science_details()}</summary>
          <p class="mono">{current?.obs_id} · MJD {current?.mjd.toFixed(6)}</p>
          <p class="stretch-note mono">{m.whole_stack()}</p>
        </details>
        <p class="explanation">
          {view.mode === "diff"
            ? m.diff_explain()
            : view.mode === "blink"
              ? m.blink_explain()
              : m.same_stretch()}
        </p>
        {#if !manifest?.track}{#if gaiaState === "loading"}<p class="mono muted" role="status">{m.gaia_pending()}</p>
        {:else if gaiaState === "failed"}<p class="mono" role="status">
            {m.loading_gaia()}
            <button onclick={() => gaiaRetry++}>{m.retry()}</button>
          </p>{:else if !star}<p class="mono muted">
            {m.no_gaia_target()}
          </p>{/if}{/if}
        {#if selected && view.ui !== "lab"}<section class="selected-spectrum" bind:this={spectrumSection} data-testid="story-spectrum">
            <h2>{m.live_spectrum()}</h2>
            <p class="mono">
              {m.pixel_selected()}: {selected[0].toFixed(6)}, {selected[1].toFixed(
                6,
              )}
            </p>
            <p role="status">{spectrumStatus}</p>
            {#if spectrumDetail}<p class="spectrum-detail" data-testid="spectrum-detail">{spectrumDetail}</p>{/if}
            {#if livePoints.length}<SpectrumPlot
                points={livePoints}
                label={m.live_spectrum()}
              /><SpectrumExportActions
                points={livePoints}
                provenance={{
                  target: manifest?.name || remoteName || undefined,
                  ra: spectrumCoords?.[0] ?? selected[0],
                  dec: spectrumCoords?.[1] ?? selected[1],
                  track: manifest?.track,
                  t0: view.t0,
                  t1: view.t1,
                  det: view.det,
                  fov: manifest?.fov_deg,
                  method: "forced_epsf",
                  dataVersion: spectrumDataVersion || undefined,
                  date: spectrumDate || undefined,
                } satisfies SpectrumExportProvenance}
              />{/if}
          </section>{/if}
      {/if}
      {#if view.ui === "lab" && manifest}
        {#if view.layers.includes("jpl")}<p class="mono" role="status">
            {jplStatus}
          </p>{/if}
        <AladinView
          ra={manifest.ra}
          dec={manifest.dec}
          fov={manifest.fov_deg}
          bind:channel={hipsFrame}
          twomass={twomassOpacity}
          showGaia={view.layers.includes("gaia")}
          stars={gaia}
          onchannel={channelChanged}
          onmove={referenceMoved}
        />
      {/if}
      {#if base}<p class="loading-progress mono" role="status">
          {m.frame_count({
            loaded: String(base.frames.length),
            total: String(base.header.frames.length),
          })}
        </p>{/if}
    </section>
    {#if !embed && view.ui === "lab"}<Inspector
        stack={active}
        index={shownIndex}
        {selected}
        points={livePoints}
        status={spectrumDetail ? `${spectrumStatus} · ${spectrumDetail}` : spectrumStatus}
        {apiBase}
        provenance={{
          target: manifest?.name || remoteName || undefined,
          ra: spectrumCoords?.[0] ?? selected?.[0],
          dec: spectrumCoords?.[1] ?? selected?.[1],
          track: manifest?.track,
          t0: view.t0,
          t1: view.t1,
          det: view.det,
          fov: manifest?.fov_deg,
          method: "forced_epsf",
          dataVersion: spectrumDataVersion || undefined,
          date: spectrumDate || undefined,
        } satisfies SpectrumExportProvenance}
      />
    {:else if !embed && manifest}<!-- On phones the notes sit under the plate: show them only once the plate has its final height, or they jump down when the timeline mounts. -->
      <div class="notes-slot" class:pending={!base?.frames.length}>
        <FieldNotes
          {manifest}
          {spectrum}
          {playing}
          ready={canShare}
          oncompare={compare}
          onplay={() => (playing = !playing)}
        />
      </div>{/if}
  </div>
  {#if embed}<a
      class="embed-brand mono"
      href={localizeHref("/explore") + "?" + serializeView(view)}
      target="_blank"
      rel="noopener">BREATHING COMETS ↗ · {m.embed_full()}</a
    >{:else}<details class="share-details" open={copyFailed}>
      <summary>{m.share()}</summary><label class="mono" for="share-link"
        >URL</label
      ><input
        id="share-link"
        readonly
        value={canShare ? shareLink : ""}
      /><button onclick={share} disabled={!canShare}>{copied ? m.copied() : m.copy_link()}</button>
      {#if !canShare}<p role="status">{m.share_wait()}</p>{:else if copyFailed}<p role="status">{m.copy_failed()}</p>{/if}
    </details>{/if}
</main>
{#if !embed}<footer class="mono">{m.credits()}<LegalLinks /></footer>
  <Onboarding bind:open={tourOpen} bind:offer={tourOffer} />{/if}
</div>

<style>
  .ui-switch {
    display: flex;
    gap: 0;
  }
  .tour-btn {
    font-size: 12px;
    min-height: 34px;
    padding: 6px 12px;
    border-color: transparent;
    text-decoration: underline;
    text-decoration-color: var(--accent);
    text-underline-offset: 4px;
  }
  .tour-btn:hover {
    border-color: var(--accent);
  }
  .tour-btn .short {
    display: none;
  }
  .ui-switch button {
    font-size: 12px;
    min-height: 34px;
    padding: 6px 10px;
  }
  .lab-layers {
    margin-bottom: 16px;
    padding: 0 18px;
    border: 1px solid var(--rule);
    border-radius: var(--r-md);
    background: var(--paper-2);
  }
  .lab-layers summary { font-size: 15px; font-weight: 500; }
  .lab-layers summary span { margin-left: 12px; color: var(--ink-2); font-size: 13px; font-weight: 400; }
  .workspace-controls > .tour-btn { margin-left: auto; }
  .tour-invite { display: flex; align-items: center; gap: 8px; }
  .tour-invite p { font-size: 13px; color: var(--ink-2); margin: 0; }
  .tour-invite button { font-size: 12px; padding: 6px 10px; }
  .workspace-controls { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; }
  .observation-guide { border-left: 2px solid var(--accent); padding: 2px 0 2px 18px; margin-bottom: 22px; max-width: 800px; }
  .observation-guide .eyebrow { display: block; margin-bottom: 6px; color: var(--accent); }
  .observation-guide summary { display: list-item; padding-block: 2px; }
  .observation-guide h1 { font-size: clamp(22px, 2.4vw, 30px); margin-bottom: 8px; }
  .observation-guide p { font-size: 15px; color: var(--ink-2); margin-bottom: 12px; }
  .guide-actions, .empty-actions { display: flex; flex-wrap: wrap; gap: 8px; }
  .guide-actions button { font-size: 13px; padding: 6px 12px; }
  .guide-actions button:first-child { color: var(--accent); border-color: color-mix(in srgb, var(--accent) 40%, var(--rule)); }
  .comparison-note { font-size: 13px; color: var(--ink-2); margin: 10px 0 0; }
  .observation-details { color: var(--ink-2); font-size: 13px; }
  .observation-details p { margin: 4px 0 12px; }
  footer {
    border: 0;
  }
  @media (max-width: 767px) {
    .tour-invite p { display: none; }
    .workspace-controls { gap: 6px; }
    .tour-invite { gap: 4px; }
    .tour-invite button { font-size: 11px; padding: 6px 8px; }
    .notes-slot.pending {
      display: none;
    }
    /* Hidden visually, still the button's accessible name. */
    .tour-btn .long {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip-path: inset(50%);
      white-space: nowrap;
    }
    .tour-btn .short {
      display: inline;
      font-size: 14px;
    }
    .tour-btn {
      min-width: 36px;
      text-decoration: none;
      border: 0;
      background: color-mix(in srgb, var(--ink) 8%, transparent);
    }
    .site-header .brand {
      white-space: nowrap;
    }
  }

  /* The explorer is an instrument for dark plates: it keeps a night-sky theme in both colour schemes. */
  .space {
    --paper: #050814;
    --paper-2: #0b1126;
    --rule: #1a2342;
    --ink: #e8ecf8;
    --ink-2: #b7c0da;
    --graphite: #8691b2;
    --accent: #7aa7ff;
    --accent-strong: #a6c4ff;
    --accent-ink: #061033;
    --co2: #f2d24b;
    --co: #5fbfc7;
    --h2o: #8fa5ff;
    --signal: #ff6b57;
    position: relative;
    min-height: 100vh;
    background: var(--paper);
    color: var(--ink);
    color-scheme: dark;
  }
  .space.embed {
    min-height: 0;
  }
  .space > header,
  .space > main,
  .space > footer {
    position: relative;
    z-index: 1;
  }
  .site-header {
    position: sticky !important;
    top: 0;
    z-index: 5 !important;
    padding: 10px var(--gutter);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
    background: color-mix(in srgb, #050814 78%, transparent);
    backdrop-filter: blur(12px);
  }
  .ui-switch {
    padding: 3px;
    border-radius: var(--r-pill);
    background: color-mix(in srgb, var(--ink) 7%, transparent);
  }
  .ui-switch button {
    border: 0;
  }
  .site-header nav {
    display: flex;
    align-items: center;
    gap: 24px;
  }
  .site-header nav a {
    font: 12px var(--font-data);
  }
  .notes-slot {
    display: contents;
  }
  main {
    min-height: 100svh; /* the footer starts below the fold, so it never shifts into view */
    padding: 18px var(--gutter) 48px;
    max-width: 1800px;
    margin: auto;
  }
  .search-section {
    margin-bottom: 18px;
  }
  form {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 6px 6px 22px;
    border-radius: var(--r-pill);
    background: color-mix(in srgb, var(--ink) 7%, transparent);
    transition: box-shadow 200ms var(--ease), background 200ms var(--ease);
  }
  form:focus-within {
    background: color-mix(in srgb, var(--ink) 10%, transparent);
    box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 70%, transparent);
  }
  form input {
    font-size: clamp(16px, 1.3vw, 19px);
    width: 100%;
    padding: 8px 0;
    border: 0;
    border-radius: 0;
    background: transparent;
    color: var(--ink);
  }
  form input:focus-visible {
    outline: none;
  }
  form input::placeholder {
    color: var(--graphite);
  }
  form button {
    white-space: nowrap;
  }
  .target-links {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 12px;
  }
  .target-links button {
    padding: 6px 14px;
    border: 0;
    font-size: 13px;
    min-height: 34px;
    color: var(--ink-2);
    background: color-mix(in srgb, var(--ink) 6%, transparent);
  }
  .target-links button:hover {
    color: var(--ink);
    background: color-mix(in srgb, var(--ink) 11%, transparent);
  }
  .target-links button.chosen {
    color: var(--accent-strong);
    background: color-mix(in srgb, var(--accent) 22%, transparent);
  }
  .explorer-grid {
    display: grid;
    grid-template-columns: minmax(0, 3fr) minmax(270px, 1fr);
    gap: 28px;
  }
  .observation {
    position: relative;
    min-width: 0;
  }
  .toolbar {
    display: flex;
    align-items: center;
    gap: 20px;
    margin-bottom: 14px;
  }
  .toolbar label {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .toolbar select {
    padding: 4px;
  }
  .gaia-toggle {
    margin-left: auto;
  }
  .empty-plate {
    aspect-ratio: 1.47;
    background: var(--plate);
    color: var(--plate-ink);
    border-radius: var(--r-lg);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 20px;
    padding: 28px;
    text-align: center;
  }
  .empty-plate small {
    max-width: 100%;
    overflow-wrap: anywhere;
  }
  .compare-dates {
    display: flex;
    gap: 12px;
    align-items: center;
    padding: 12px 0 0;
    flex-wrap: wrap;
  }
  .compare-dates label {
    font: 11px var(--font-data);
    display: flex;
    gap: 9px;
    align-items: center;
  }
  .compare-dates select {
    max-width: 100%;
    font-size: 11px;
  }
  .metadata {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    padding: 14px 0 10px;
    color: var(--ink-2);
    overflow-wrap: anywhere;
  }
  .metadata span {
    padding: 5px 12px;
    border-radius: var(--r-pill);
    background: color-mix(in srgb, var(--ink) 6%, transparent);
  }
  .stretch-note {
    color: var(--graphite);
    font-size: 10px;
  }
  .explanation {
    font-size: 17px;
    line-height: 1.55;
    max-width: 650px;
    color: var(--ink-2);
  }
  .loading-progress {
    color: var(--graphite);
    font-size: 12px;
  }
  .share-details {
    margin-top: 28px;
  }
  .share-details input {
    display: block;
    width: 100%;
    font: 12px var(--font-data);
    margin: 12px 0;
  }
  .share-details summary {
    font-size: 13px;
    cursor: pointer;
  }
  .moving-link {
    margin-left: 8px;
    color: var(--accent);
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .selected-spectrum {
    scroll-margin-top: 88px;
    max-width: 650px;
    margin-top: 16px;
    padding: 20px;
    border-radius: var(--r-lg);
    background: color-mix(in srgb, var(--ink) 5%, transparent);
  }
  .spectrum-detail {
    margin: 4px 0 12px;
    font-size: 14px;
    color: var(--graphite);
  }
  .embedded {
    padding: 0;
  }
  .embedded .explorer-grid {
    display: block;
  }
  .track-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px 14px;
    padding: 10px 14px;
    margin-bottom: 10px;
    border: 1px solid color-mix(in srgb, var(--accent) 35%, var(--rule));
    border-radius: var(--r-md);
    background: color-mix(in srgb, var(--ink) 4%, transparent);
  }
  .track-badge {
    font-size: 12px;
    color: var(--accent-strong);
  }
  .track-window-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .track-window-row label {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--ink-2);
  }
  .track-window-row select {
    max-width: min(340px, 72vw);
  }
  .track-window-row button {
    font-size: 12px;
    padding: 6px 10px;
  }
  .embed-brand {
    display: block;
    text-decoration: none;
    text-align: right;
    padding: 8px;
  }
  .embedded .toolbar {
    padding: 8px;
    margin: 0;
  }
  .embedded .metadata,
  .embedded :global(.timeline) {
    padding: 10px;
  }
  .embedded .explanation,
  .embedded .stretch-note {
    display: none;
  }
  @media (max-width: 1000px) {
    .explorer-grid {
      grid-template-columns: minmax(0, 2.3fr) minmax(240px, 1fr);
    }
    .toolbar {
      gap: 10px;
    }
  }
  @media (max-width: 767px) {
    main {
      padding-top: 20px;
    }
    .site-header {
      padding: 14px 16px;
    }
    .site-header .brand {
      font-size: 11px;
      letter-spacing: 0.1em;
    }
    .site-header .header-actions {
      gap: 12px;
    }
    .site-header .header-actions button {
      font-size: 11px;
      padding: 6px;
    }
    .explorer-grid {
      display: block;
    }
    .lab-layers summary span { display: block; margin: 4px 0 0; }
    .observation-guide { padding-left: 14px; margin-bottom: 18px; }
    .guide-actions { display: grid; }
    .target-links {
      gap: 8px;
      flex-wrap: nowrap;
      overflow-x: auto;
      padding-bottom: 6px;
    }
    .target-links button { flex-shrink: 0; }
    .search-section {
      margin-bottom: 24px;
    }
    .toolbar {
      flex-wrap: wrap;
      gap: 10px;
    }
    .toolbar :global(button) {
      font-size: 13px;
      padding: 7px 12px;
    }
    .gaia-toggle {
      margin-left: 0;
    }
    .empty-plate {
      aspect-ratio: 1;
    }
    .compare-dates {
      gap: 6px;
    }
    .compare-dates label {
      flex: 1;
      display: block;
      min-width: 0;
    }
    .compare-dates select {
      display: block;
      width: 100%;
      margin-top: 5px;
    }
    .metadata {
      font-size: 10px;
      gap: 6px;
    }
    footer {
      font-size: 10px;
    }
  }
</style>
