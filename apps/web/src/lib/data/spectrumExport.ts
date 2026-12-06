import buildInfo from "../../../static/data/build.json";
import type { SpectrumPoint } from "./types.js";

export type SpectrumExportProvenance = {
  target?: string;
  ra?: number;
  dec?: number;
  track?: string;
  t0?: number;
  t1?: number;
  det?: number | string;
  fov?: number;
  method?: string;
  dataVersion?: string;
  indexVersion?: string;
  swcs?: string;
  commit?: string;
  date?: string;
};

type MetaEntry = [string, string | number];

function defaultIndexVersion(): string {
  const dv = buildInfo.data_version;
  const idx = buildInfo.exposure_index;
  return `${dv.releases.join("+")};${dv.l2};rows=${idx.rows_d4_d6};mjd_max=${idx.last_exposure_mjd}`;
}

export function buildProvenanceMeta(provenance: SpectrumExportProvenance): MetaEntry[] {
  const indexVersion = provenance.indexVersion ?? defaultIndexVersion();
  const swcs = provenance.swcs ?? buildInfo.data_version.spectral_wcs;
  const commit = provenance.commit ?? buildInfo.git.commit;
  const exportDate = provenance.date ?? new Date().toISOString();
  const entries: MetaEntry[] = [
    ["source", "Breathing Comets · SPHEREx Level-2"],
    ["index_version", indexVersion],
    ["swcs", swcs],
    ["commit", commit],
    ["export_date", exportDate],
    ["method", provenance.method ?? "forced_epsf"],
    ["flux_unit", "mJy"],
    ["wavelength_unit", "um"],
  ];
  if (provenance.dataVersion) entries.push(["api_data_version", provenance.dataVersion]);
  if (provenance.target) entries.push(["target", provenance.target]);
  if (provenance.track) entries.push(["track", provenance.track]);
  if (provenance.ra !== undefined && Number.isFinite(provenance.ra))
    entries.push(["ra_deg", Number(provenance.ra.toFixed(6))]);
  if (provenance.dec !== undefined && Number.isFinite(provenance.dec))
    entries.push(["dec_deg", Number(provenance.dec.toFixed(6))]);
  if (provenance.det !== undefined && provenance.det !== "")
    entries.push(["det", String(provenance.det)]);
  if (provenance.fov !== undefined && Number.isFinite(provenance.fov))
    entries.push(["fov_deg", provenance.fov]);
  if (provenance.t0 !== undefined && Number.isFinite(provenance.t0))
    entries.push(["t0_mjd", provenance.t0]);
  if (provenance.t1 !== undefined && Number.isFinite(provenance.t1))
    entries.push(["t1_mjd", provenance.t1]);
  return entries;
}

function csvCell(value: string | number | boolean | null | undefined): string {
  if (value === null || value === undefined || value === "") return "";
  const str = String(value);
  return /[",\n\r]/.test(str) ? `"${str.replace(/"/g, '""')}"` : str;
}

function ecsvCell(value: string | number | boolean | null | undefined): string {
  if (typeof value === "boolean") return value ? "True" : "False";
  return csvCell(value);
}

function xmlEscape(value: string | number): string {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function rowValues(p: SpectrumPoint) {
  return {
    lam_um: p.lam,
    bw_um: p.bw ?? "",
    flux_mjy: p.f,
    err_mjy: p.e,
    sat: Boolean(p.sat),
    mjd: p.mjd ?? "",
    obs_id: p.obs_id ?? "",
    det: p.det ?? "",
    s3_key: p.s3_key ?? "",
  };
}

const COLUMNS = ["lam_um", "bw_um", "flux_mjy", "err_mjy", "sat", "mjd", "obs_id", "det", "s3_key"] as const;

export function spectrumToCsv(points: SpectrumPoint[], provenance: SpectrumExportProvenance = {}): string {
  const meta = buildProvenanceMeta(provenance);
  const lines = [
    ...meta.map(([k, v]) => `# ${k}: ${v}`),
    COLUMNS.join(","),
    ...points.map((p) => {
      const r = rowValues(p);
      return COLUMNS.map((c) => csvCell(r[c])).join(",");
    }),
  ];
  return lines.join("\n") + "\n";
}

export function spectrumToEcsv(points: SpectrumPoint[], provenance: SpectrumExportProvenance = {}): string {
  const meta = buildProvenanceMeta(provenance);
  const header = [
    "# %ECSV 1.0",
    "# ---",
    "# delimiter: ','",
    "# datatype:",
    "# - {name: lam_um, unit: um, datatype: float64}",
    "# - {name: bw_um, unit: um, datatype: float64}",
    "# - {name: flux_mjy, unit: mJy, datatype: float64}",
    "# - {name: err_mjy, unit: mJy, datatype: float64}",
    "# - {name: sat, datatype: bool}",
    "# - {name: mjd, unit: d, datatype: float64}",
    "# - {name: obs_id, datatype: string}",
    "# - {name: det, datatype: int32}",
    "# - {name: s3_key, datatype: string}",
    "# meta: !!omap",
    ...meta.map(([k, v]) => `# - {${k}: ${typeof v === "number" ? v : JSON.stringify(String(v))}}`),
    "# schema: astropy-2.0",
    COLUMNS.join(","),
  ];
  const rows = points.map((p) => {
    const r = rowValues(p);
    return COLUMNS.map((c) => ecsvCell(r[c])).join(",");
  });
  return [...header, ...rows].join("\n") + "\n";
}

export function spectrumToVotable(points: SpectrumPoint[], provenance: SpectrumExportProvenance = {}): string {
  const meta = buildProvenanceMeta(provenance);
  const infos = meta.map(
    ([k, v]) => `    <INFO name="${xmlEscape(k)}" value="${xmlEscape(v)}" />`,
  );
  const params = meta.map(([k, v]) =>
    typeof v === "number"
      ? `    <PARAM name="${xmlEscape(k)}" datatype="double" value="${xmlEscape(v)}" />`
      : `    <PARAM name="${xmlEscape(k)}" datatype="char" arraysize="*" value="${xmlEscape(v)}" />`,
  );
  const rows = points.map((p) => {
    const r = rowValues(p);
    const cells = COLUMNS.map((c) => {
      const val = r[c];
      if (val === "" || val === null || val === undefined) return "<TD></TD>";
      if (typeof val === "boolean") return `<TD>${val ? "true" : "false"}</TD>`;
      return `<TD>${xmlEscape(val)}</TD>`;
    }).join("");
    return `          <TR>${cells}</TR>`;
  });
  return [
    '<?xml version="1.0" encoding="utf-8"?>',
    '<VOTABLE version="1.4" xmlns="http://www.ivoa.net/xml/VOTable/v1.3">',
    '  <RESOURCE type="results">',
    ...infos,
    ...params,
    '    <TABLE name="spectrum">',
    '      <FIELD name="lam_um" datatype="double" unit="um" ucd="em.wl" />',
    '      <FIELD name="bw_um" datatype="double" unit="um" ucd="instr.bandwidth" />',
    '      <FIELD name="flux_mjy" datatype="double" unit="mJy" ucd="phot.flux.density" />',
    '      <FIELD name="err_mjy" datatype="double" unit="mJy" ucd="stat.error;phot.flux.density" />',
    '      <FIELD name="sat" datatype="boolean" />',
    '      <FIELD name="mjd" datatype="double" unit="d" ucd="time.epoch" />',
    '      <FIELD name="obs_id" datatype="char" arraysize="*" ucd="meta.id;obs" />',
    '      <FIELD name="det" datatype="int" ucd="instr.det" />',
    '      <FIELD name="s3_key" datatype="char" arraysize="*" ucd="meta.file" />',
    "      <DATA>",
    "        <TABLEDATA>",
    ...rows,
    "        </TABLEDATA>",
    "      </DATA>",
    "    </TABLE>",
    "  </RESOURCE>",
    "</VOTABLE>",
    "",
  ].join("\n");
}

export function spectrumFilename(provenance: SpectrumExportProvenance, ext: "csv" | "ecsv" | "vot"): string {
  const base = provenance.target
    ? provenance.target.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")
    : provenance.ra !== undefined && provenance.dec !== undefined
      ? `spherex_${provenance.ra.toFixed(4)}_${provenance.dec.toFixed(4)}`
      : "spherex_spectrum";
  return `${base}-spectrum.${ext}`;
}
