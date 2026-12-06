<script lang="ts">
  import * as m from "#lib/paraglide/messages.js";
  import {
    spectrumFilename,
    spectrumToCsv,
    spectrumToEcsv,
    spectrumToVotable,
    type SpectrumExportProvenance,
  } from "#lib/data/spectrumExport.js";
  import type { SpectrumPoint } from "#lib/data/types.js";

  let {
    points,
    provenance = {},
  }: {
    points: SpectrumPoint[];
    provenance?: SpectrumExportProvenance;
  } = $props();

  function trigger(ext: "csv" | "ecsv" | "vot", mime: string, body: string) {
    const blob = new Blob([body], { type: `${mime};charset=utf-8` });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = spectrumFilename(provenance, ext);
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
</script>

{#if points.length}
  <div class="export-actions" data-testid="spectrum-export">
    <span class="mono export-label">{m.download_spectrum()}</span>
    <button
      type="button"
      class="export-btn mono"
      data-testid="export-csv"
      onclick={() => trigger("csv", "text/csv", spectrumToCsv(points, provenance))}
      >CSV</button
    >
    <button
      type="button"
      class="export-btn mono"
      data-testid="export-ecsv"
      onclick={() => trigger("ecsv", "text/plain", spectrumToEcsv(points, provenance))}
      >ECSV</button
    >
    <button
      type="button"
      class="export-btn mono"
      data-testid="export-votable"
      onclick={() => trigger("vot", "application/x-votable+xml", spectrumToVotable(points, provenance))}
      >VOTable</button
    >
  </div>
{/if}

<style>
  .export-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 10px;
  }
  .export-label {
    font-size: 12px;
    color: var(--ink-2, var(--graphite, inherit));
    margin-right: 4px;
  }
  .export-btn {
    cursor: pointer;
    font-size: 12px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid color-mix(in srgb, currentColor 28%, transparent);
    background: transparent;
    color: inherit;
  }
  .export-btn:hover {
    border-color: currentColor;
  }
</style>
