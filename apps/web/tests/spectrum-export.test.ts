import { describe, expect, it } from "vitest";
import buildInfo from "../static/data/build.json";
import {
  spectrumFilename,
  spectrumToCsv,
  spectrumToEcsv,
  spectrumToVotable,
} from "../src/lib/data/spectrumExport.js";
import type { SpectrumPoint } from "../src/lib/data/types.js";

const SAMPLE_POINTS: SpectrumPoint[] = [
  {
    lam: 2.415,
    bw: 0.042,
    f: 12.345,
    e: 0.25,
    sat: false,
    mjd: 61041.123456,
    obs_id: "2025W32_2D_0189_4",
    det: 4,
    s3_key: "dr1/level2/2025W32/2025W32_2D_0189_4.fits",
  },
  {
    lam: 4.26,
    bw: null,
    f: 8.9,
    e: 0.4,
    sat: true,
    mjd: 61042.5,
  },
];

const PROVENANCE = {
  target: "29P/Schwassmann-Wachmann",
  ra: 150.609552,
  dec: 2.116248,
  track: "90000393",
  t0: 61010,
  t1: 61055,
  det: 5,
  fov: 0.1,
  date: "2026-12-06T01:40:00.000Z",
};

describe("spectrumExport", () => {
  it("writes ECSV 1.0 with full provenance, delimiter, and column metadata", () => {
    const ecsv = spectrumToEcsv(SAMPLE_POINTS, PROVENANCE);
    expect(ecsv).toContain("# %ECSV 1.0");
    expect(ecsv).toContain("# delimiter: ','");
    expect(ecsv).toContain(buildInfo.data_version.spectral_wcs);
    expect(ecsv).toContain(buildInfo.git.commit);
    expect(ecsv).toContain(`rows=${buildInfo.exposure_index.rows_d4_d6}`);
    expect(ecsv).toContain('# - {export_date: "2026-12-06T01:40:00.000Z"}');
    expect(ecsv).toContain('# - {track: "90000393"}');
    expect(ecsv).toContain("# - {t0_mjd: 61010}");
    expect(ecsv).toContain("# - {t1_mjd: 61055}");
    expect(ecsv).toContain("lam_um,bw_um,flux_mjy,err_mjy,sat,mjd,obs_id,det,s3_key");
    expect(ecsv).toContain("2.415,0.042,12.345,0.25,False,61041.123456,2025W32_2D_0189_4,4,");
    expect(ecsv).toContain("4.26,,8.9,0.4,True,61042.5,,,");
  });

  it("writes XML-escaped VOTable 1.4 with provenance INFO/PARAM elements", () => {
    const vot = spectrumToVotable(SAMPLE_POINTS, { ...PROVENANCE, target: "R&D <Comet>" });
    expect(vot).toContain('<VOTABLE version="1.4"');
    expect(vot).toContain(`<INFO name="swcs" value="${buildInfo.data_version.spectral_wcs}" />`);
    expect(vot).toContain(`<INFO name="commit" value="${buildInfo.git.commit}" />`);
    expect(vot).toContain('<INFO name="target" value="R&amp;D &lt;Comet&gt;" />');
    expect(vot).toContain('<PARAM name="ra_deg" datatype="double" value="150.609552" />');
    expect(vot).toContain('<FIELD name="lam_um" datatype="double" unit="um"');
    expect(vot).toContain("<TD>2.415</TD><TD>0.042</TD><TD>12.345</TD>");
    expect(vot).toContain("<TD>4.26</TD><TD></TD><TD>8.9</TD><TD>0.4</TD><TD>true</TD><TD>61042.5</TD><TD></TD><TD></TD><TD></TD>");
  });

  it("writes CSV comments with provenance and stable filenames", () => {
    const csv = spectrumToCsv(SAMPLE_POINTS, PROVENANCE);
    expect(csv).toContain(`# swcs: ${buildInfo.data_version.spectral_wcs}`);
    expect(csv).toContain("2.415,0.042,12.345,0.25,false,61041.123456,2025W32_2D_0189_4,4,");
    expect(spectrumFilename(PROVENANCE, "ecsv")).toBe("29p-schwassmann-wachmann-spectrum.ecsv");
    expect(spectrumFilename({ ra: 10.5, dec: -2.25 }, "vot")).toBe("spherex_10.5000_-2.2500-spectrum.vot");
  });
});
