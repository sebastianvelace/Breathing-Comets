import { test, expect } from "@playwright/test";

test("searching a comet explains why it moves and links to its tracked page", async ({ page }) => {
  await page.goto("/explore?target=barnard&ui=story");
  const search = page.getByPlaceholder(/Search the sky/);
  await expect(search).toBeEnabled();
  await search.fill("29P");
  await search.press("Enter");
  const link = page.getByTestId("moving-link");
  await expect(link).toBeVisible({ timeout: 30000 });
  await expect(link).toHaveAttribute("href", "/comets/29p-schwassmann-wachmann");
  await expect(page.getByRole("status").first()).toContainText("moves across the sky");
  await link.click();
  await expect(page).toHaveURL(/\/comets\/29p-schwassmann-wachmann$/);
});

test("3I/ATLAS resolves through its C/2025 N1 designation to the detail page, also in Spanish", async ({ page }) => {
  await page.goto("/es/explore?target=barnard&ui=story");
  const search = page.locator("#sky-search");
  await expect(search).toBeEnabled();
  await search.fill("C/2025 N1");
  await search.press("Enter");
  await expect(page.getByTestId("moving-link")).toHaveAttribute("href", "/es/comets/3i-atlas", { timeout: 30000 });
});

test("a target caveat is shown once, beside the measurement it qualifies", async ({ page }) => {
  await page.goto("/explore?target=eps-indi-b&ui=story");
  const caveats = page.getByTestId("field-caveat");
  await expect(caveats).toHaveCount(1);
  await expect(caveats).toContainText("277–294 mas");
  const card = page.locator(".field-notes .notes section", { has: caveats });
  await expect(card).toContainText("Parallax");
  await page.goto("/explore?target=wise-0855&ui=story");
  await expect(page.getByTestId("field-caveat")).toHaveCount(1);
  await expect(page.locator(".field-notes").getByText(/14% of the W2 response/)).toHaveCount(1);
});

test("clicking the sky in Story brings the measured spectrum into view", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 860 });
  await page.goto("/explore?target=wise-0855&ui=story");
  await expect
    .poll(async () => Number(await page.getByTestId("timeline").getAttribute("data-frame-count")))
    .toBeGreaterThan(0);
  const canvas = page.locator("canvas").first();
  const box = (await canvas.boundingBox())!;
  await page.mouse.click(box.x + box.width * 0.3, box.y + box.height * 0.4);
  const spectrum = page.getByTestId("story-spectrum");
  await expect(spectrum).toBeInViewport({ timeout: 10000 });
});

test("an unknown address returns a real 404 page", async ({ request }) => {
  test.skip(!process.env.PLAYWRIGHT_BASE_URL, "Cloudflare Pages serves 404.html; the local preview server does not");
  const response = await request.get("/this-part-of-the-sky-is-empty");
  expect(response.status()).toBe(404);
  expect(await response.text()).toContain("This part of the sky is empty.");
});

test("every product header links to the repository with an accessible GitHub icon", async ({ page }) => {
  for (const path of ["/", "/explore?target=barnard", "/comets", "/neo", "/method", "/about", "/terms", "/es/privacy"]) {
    await page.goto(path);
    const link = page.getByTestId("github-link").first();
    await expect(link, path).toBeVisible();
    await expect(link).toHaveAttribute("href", "https://github.com/sebastianvelace/Breathing-Comets");
    await expect(link).toHaveAccessibleName(/GitHub/);
  }
});

test("terms and privacy exist in both languages and are linked from every footer", async ({ page }) => {
  for (const [path, heading] of [["/terms", "Terms of use"], ["/privacy", "Privacy notice"], ["/es/terms", "Términos de uso"], ["/es/privacy", "Aviso de privacidad"]]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
  }
  await page.goto("/terms");
  await expect(page.getByTestId("legal-page")).toContainText("not operated, endorsed, sponsored or reviewed by NASA");
  await page.goto("/privacy");
  await expect(page.getByTestId("legal-page")).toContainText("Cloudflare Web Analytics");
  await expect(page.getByTestId("legal-page")).toContainText("--no-access-log");
  await page.goto("/es/privacy");
  await expect(page.getByTestId("legal-page")).toContainText("Cloudflare Web Analytics");
  await expect(page.getByTestId("legal-page")).not.toContainText("ni analítica");
  for (const path of ["/", "/explore?target=barnard", "/comets", "/comets/3i-atlas", "/neo", "/method", "/about"]) {
    await page.goto(path);
    const links = page.getByTestId("legal-links").first();
    await expect(links.getByRole("link", { name: "Terms of use" }), path).toHaveAttribute("href", "/terms");
    await expect(links.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/privacy");
  }
});

test("no NASA logo or insignia image is served on the product pages", async ({ page }) => {
  for (const path of ["/", "/explore?target=barnard", "/comets", "/neo", "/about", "/terms"]) {
    await page.goto(path);
    const sources = await page.locator("img, image, use").evaluateAll((els) =>
      els.map((e) => (e.getAttribute("src") ?? e.getAttribute("href") ?? e.getAttribute("xlink:href") ?? "") + " " + (e.getAttribute("alt") ?? "")),
    );
    for (const s of sources) expect(s.toLowerCase(), path).not.toMatch(/nasa[-_ ]?(logo|meatball|insignia|worm)|meatball/);
  }
});

test("a sparse spectrum explains why exposures are missing and flags saturation", async ({ page }) => {
  const lines = [
    { type: "status", stage: "reading_pixels", exposures: 4 },
    { obs_id: "a", det: 4, lam_um: 2.5, flux_mjy: 900, err_mjy: 9, sat: true, mjd: 61000 },
    { obs_id: "b", det: 4, error: { code: "MEASUREMENT_UNAVAILABLE", message: "Insufficient valid pixels for forced photometry", transient: false } },
    { obs_id: "c", det: 4, error: { code: "MEASUREMENT_UNAVAILABLE", message: "Insufficient valid pixels for forced photometry", transient: false } },
    { obs_id: "d", det: 4, error: { code: "MEASUREMENT_UNAVAILABLE", message: "Source outside the reliable detector interior", transient: false } },
    { type: "complete", points: 1, rejected: 3 },
  ];
  await page.route(/\/v1\/spectrum\?/, (route) =>
    route.fulfill({ contentType: "application/x-ndjson", body: lines.map((l) => JSON.stringify(l)).join("\n") + "\n" }));
  await page.setViewportSize({ width: 1366, height: 860 });
  await page.goto("/explore?target=wise-0855&ui=story");
  await expect.poll(async () => Number(await page.getByTestId("timeline").getAttribute("data-frame-count"))).toBeGreaterThan(0);
  const box = (await page.locator("canvas").first().boundingBox())!;
  await page.mouse.click(box.x + box.width * 0.3, box.y + box.height * 0.4);
  const detail = page.getByTestId("spectrum-detail");
  await expect(detail).toContainText("1 of 1 points are saturated");
  await expect(detail).toContainText("2 with too few valid pixels");
  await expect(detail).toContainText("1 too close to the detector edge");
});
