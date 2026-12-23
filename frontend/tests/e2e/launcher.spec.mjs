// The Applications panel on the dashboard, the collapsed menu and the first look of 0.8.
import { expect, test } from "@playwright/test";

const open = async (page, saved = {}) => {
  await page.addInitScript((s) => {
    if (sessionStorage.getItem("seeded")) return; // a reload keeps what the person chose
    sessionStorage.setItem("seeded", "1");
    localStorage.removeItem("xiaoer.look"); // the login setup has already opened the app once
    for (const k in s) localStorage.setItem(k, JSON.stringify(s[k]));
  }, { "xiaoer.uiLang": "en", ...saved });
  await page.goto("/#/dashboard");
  await expect(page.locator(".launcher")).toBeVisible();
};

test("find a tool, open it with Enter, filter by group", async ({ page }) => {
  await open(page);
  const find = page.getByLabel("Find a tool");
  const apps = page.locator(".launcher-apps a");
  const all = await apps.count();
  await find.fill("video");
  await expect(apps).toHaveCount(5);
  await find.fill("zzz");
  await expect(page.locator(".launcher [role=status]")).toBeVisible();
  await find.fill("");
  await expect(apps).toHaveCount(all);
  const group = page.getByRole("button", { name: "Automation" });
  await group.click();
  await expect(group).toHaveAttribute("aria-pressed", "true");
  expect(await apps.count()).toBeLessThan(all);
  await group.click();
  await expect(apps).toHaveCount(all);
  await find.fill("reel gen");
  await find.press("Enter");
  await expect(page).toHaveURL(/#\/create\/auto/);
});

for (const height of [1080, 900, 768, 640])
  test(`the collapsed menu keeps clear of the expand button at ${height} px`, async ({ page }) => {
    await page.setViewportSize({ width: 1366, height });
    await open(page, { "xiaoer.sidebar": "collapsed" });
    const { nav, last, button, shown } = await page.evaluate(() => {
      const box = (s) => document.querySelector(s).getBoundingClientRect();
      const n = document.querySelector("#studio-nav");
      const links = [...n.querySelectorAll("a")];
      return { nav: box("#studio-nav").bottom, last: links.at(-1).getBoundingClientRect().bottom, button: box(".collapse-btn").top, shown: getComputedStyle(n).overflowY };
    });
    expect(nav).toBeLessThanOrEqual(button + 1);
    if (shown === "visible") expect(last).toBeLessThanOrEqual(button + 1); // a low window scrolls the menu instead
    await expect(page.locator("#studio-nav").getByRole("link", { name: "Settings" })).toHaveCount(1);
  });

test("the new look opens light once, then the choice counts", async ({ page }) => {
  await open(page, { "xiaoer.theme": "dark" });
  const html = page.locator("html");
  await expect(html).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: /dark/i }).click();
  await expect(html).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", "dark");
});
