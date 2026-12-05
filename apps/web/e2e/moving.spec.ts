import { test, expect } from "@playwright/test";

test("searching a moving target loads centered frames and lets the user step across 45-day windows", async ({ page }) => {
  await page.goto("/explore?target=barnard&ui=story");
  const search = page.getByPlaceholder(/Search the sky/);
  await expect(search).toBeEnabled();
  await search.fill("3I/ATLAS");
  await search.press("Enter");

  const controls = page.getByTestId("track-controls");
  await expect(controls).toBeVisible({ timeout: 30000 });
  const windowSelect = page.getByTestId("track-window-select");
  await expect(windowSelect).toBeVisible({ timeout: 30000 });

  await expect
    .poll(async () => Number(await page.getByTestId("timeline").getAttribute("data-frame-count")), { timeout: 60000 })
    .toBeGreaterThan(0);

  await expect(page.getByTestId("frame-metadata")).toBeVisible();

  const optionCount = await windowSelect.locator("option").count();
  expect(optionCount).toBeGreaterThan(1);
  const currentIdx = await windowSelect.inputValue();
  const prevBtn = page.getByTestId("track-prev");
  await expect(prevBtn).toBeEnabled();
  await prevBtn.click();
  await expect(windowSelect).not.toHaveValue(currentIdx);
});
