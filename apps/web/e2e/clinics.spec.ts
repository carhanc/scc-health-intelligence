import { test, expect, type APIRequestContext } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { trackConsoleErrors } from "./helpers";

/** The mobile clinic planner reads tables that arrive with a data release.
 * Until the release the API serves contains them, the page must say so
 * plainly instead of failing; once it does, the whole flow is exercised. */
const API = "http://localhost:8000";

async function plannerAvailable(request: APIRequestContext): Promise<boolean> {
  const response = await request.get(`${API}/api/v1/clinic-planner/options`);
  return response.status() === 200;
}

test.describe("Evaluate mobile clinics", () => {
  test("is reachable from the Getting to care tabs and from the map home", async ({ page }) => {
    await page.goto("/access-lab");
    const care = page.getByRole("list", { name: "Getting to care sections" });
    await care.getByRole("link", { name: "Evaluate mobile clinics" }).click();
    await expect(page).toHaveURL(/\/clinics$/);
    await expect(page.getByRole("heading", { name: "Evaluate mobile clinics", level: 1 })).toBeVisible();

    await page.goto("/");
    const button = page.getByRole("link", { name: "Evaluate mobile clinics" }).first();
    await expect(button).toBeVisible({ timeout: 30_000 });
    await button.click();
    await expect(page).toHaveURL(/\/clinics$/);
  });

  test("says clearly when the data release does not include the planner yet", async ({ page, request }) => {
    test.skip(await plannerAvailable(request), "The planner is in this data release, so the unavailable state does not apply.");
    await page.goto("/clinics");
    await expect(page.getByText("The planner isn't available in this data release yet")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByRole("link", { name: "See the fixed mobile service scenarios" })).toBeVisible();
  });

  test("an older data service without the planner gets the same plain message, not a raw error", async ({ page }) => {
    await page.route("**/api/v1/clinic-planner/**", (route) =>
      route.fulfill({
        status: 404,
        contentType: "application/json",
        headers: { "access-control-allow-origin": "*" },
        body: JSON.stringify({ detail: "Not Found" }),
      }),
    );
    await page.goto("/clinics");
    await expect(page.getByText("The planner isn't available in this data release yet")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText("Not Found", { exact: true })).toHaveCount(0);
  });

  test.describe("with the planner in the data release", () => {
    test.beforeEach(async ({ request }) => {
      test.skip(!(await plannerAvailable(request)), "Planner tables are not in this data release yet.");
    });

    test("shows a plain-language result, map, stops, comparison, and ranked neighborhoods", async ({ page }) => {
      const errors = trackConsoleErrors(page);
      await page.goto("/clinics");
      await expect(
        page.getByRole("heading", { name: /^5 clinics at the stops below would put .* within 2 miles of a clinic\.$/ }),
      ).toBeVisible({ timeout: 30_000 });
      await expect(page.getByRole("application", { name: /Map of Santa Clara County neighborhoods/ })).toBeVisible();
      await expect(page.getByRole("heading", { name: "How this compares with simpler choices" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "Where the clinics would go" })).toBeVisible();
      await expect(page.getByRole("list", { name: "Map key" })).toBeVisible();
      const sites = page.getByRole("region", { name: "Where the clinics would go" }).getByRole("listitem");
      await expect(sites).toHaveCount(5);

      const ranking = page.getByRole("region", { name: "Neighborhoods ranked by need" });
      await expect(ranking.getByRole("table")).toBeVisible();
      await expect(ranking.getByRole("row").nth(1)).toContainText("Census Tract");
      expect(errors.filter((e) => !/Failed to load resource/.test(e)), errors.join("\n")).toEqual([]);
    });

    test("changing the settings updates the result and the shareable link", async ({ page }) => {
      await page.goto("/clinics");
      await expect(page.getByRole("heading", { name: /^5 clinics at the stops below/ })).toBeVisible({ timeout: 30_000 });

      await page.getByLabel("2. How many clinics?").selectOption("10");
      await expect(page.getByRole("heading", { name: /^10 clinics at the stops below/ })).toBeVisible();
      await expect(page).toHaveURL(/sites=10/);

      await page.getByRole("radio", { name: "1 mile" }).click();
      await expect(page.getByRole("heading", { name: /within 1 mile of a clinic\.$/ })).toBeVisible();
      await expect(page).toHaveURL(/miles=1/);

      const lens = page.getByLabel("1. Who should clinics prioritize?");
      await lens.selectOption("environmental_burden_priority_v1");
      await expect(page.getByText(/Environmental burden \u00b7 10 clinics \u00b7 within 1 mile/)).toBeVisible();
      await expect(page).toHaveURL(/lens=environmental_burden_priority_v1/);

      // The link reproduces the same plan.
      await page.reload();
      await expect(page.getByLabel("2. How many clinics?")).toHaveValue("10");
      await expect(page.getByRole("radio", { name: "1 mile" })).toBeChecked();
      await expect(lens).toHaveValue("environmental_burden_priority_v1");
    });

    test("unknown values in the link fall back to the defaults instead of an error", async ({ page }) => {
      await page.goto("/clinics?lens=nope&sites=99&miles=7");
      await expect(page.getByRole("heading", { name: /^5 clinics at the stops below .* within 2 miles/ })).toBeVisible({
        timeout: 30_000,
      });
    });

    test("more clinics never reach fewer high-need residents", async ({ page }) => {
      const reached = async (sites: number) => {
        await page.goto(`/clinics?sites=${sites}&miles=2`);
        const text = await page
          .getByRole("heading", { name: new RegExp(`^${sites} clinics? at the stops below`) })
          .innerText({ timeout: 30_000 });
        const match = text.match(/put ([\d,]+) of the/);
        return Number(match![1]!.replace(/,/g, ""));
      };
      const a = await reached(3);
      const b = await reached(8);
      expect(b).toBeGreaterThanOrEqual(a);
    });

    test("the ranking can be filtered and downloaded as CSV with tract IDs kept as text", async ({ page }) => {
      await page.goto("/clinics");
      const ranking = page.getByRole("region", { name: "Neighborhoods ranked by need" });
      await expect(ranking.getByRole("table")).toBeVisible({ timeout: 30_000 });
      await ranking.getByRole("radio", { name: /^All \d+/ }).click();
      await expect(ranking.getByRole("row")).not.toHaveCount(2);
      await ranking.getByRole("radio", { name: /Highest need, within reach/ }).click();
      await expect(ranking.getByRole("cell", { name: "Yes" }).first()).toBeVisible();

      const [download] = await Promise.all([
        page.waitForEvent("download"),
        ranking.getByRole("button", { name: /Download all \d+ as CSV/ }).click(),
      ]);
      expect(download.suggestedFilename()).toMatch(/^mobile-clinic-plan-health_burden-5-clinics-2-miles\.csv$/);
      const fs = await import("node:fs/promises");
      const body = await fs.readFile((await download.path())!, "utf8");
      expect(body).toMatch(/="06085\d{6}"/);
      expect(body).toContain("not a decided plan");
    });

    test("the page states its limits and never claims outcomes", async ({ page }) => {
      await page.goto("/clinics");
      const notes = page.getByRole("region", { name: "What this does and does not tell you" });
      await expect(notes).toBeVisible({ timeout: 30_000 });
      const text = (await page.locator("main").innerText()).toLowerCase();
      expect(text).toContain("not a decided plan");
      expect(text).toContain("straight-line");
      for (const banned of ["people served", "lives saved", "will improve", "will reduce"]) {
        expect(text, banned).not.toContain(banned);
      }
    });

    test("has no serious or critical accessibility violations", async ({ page }) => {
      await page.goto("/clinics");
      await expect(page.getByRole("heading", { name: /^5 clinics at the stops below/ })).toBeVisible({ timeout: 30_000 });
      const results = await new AxeBuilder({ page }).analyze();
      const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious, JSON.stringify(serious, null, 2)).toEqual([]);
    });
  });
});
