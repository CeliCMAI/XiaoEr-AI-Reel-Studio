// Dialogs, messages, press feedback and the main button of the reel page.
import { expect, test } from "@playwright/test";

const open = async (page, hash, lang = "en") => {
  await page.addInitScript((l) => localStorage.setItem("xiaoer.uiLang", JSON.stringify(l)), lang);
  await page.goto(`/#/${hash}`);
};

test("typing in a dialog keeps the focus, letter by letter", async ({ page }) => {
  await open(page, "master");
  const opener = page.getByRole("button", { name: "Emergency stop" });
  await opener.click();
  const box = page.getByRole("dialog").getByRole("textbox");
  await expect(box).toBeFocused();
  await page.keyboard.type("too hot", { delay: 30 });
  await expect(box).toHaveValue("too hot");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(opener).toBeFocused();
});

test("Tab stays inside the dialog", async ({ page }) => {
  await open(page, "master");
  await page.getByRole("button", { name: "Emergency stop" }).click();
  for (const key of ["Tab", "Shift+Tab"])
    for (let i = 0; i < 6; i++) {
      await page.keyboard.press(key);
      expect(await page.evaluate(() => !!document.activeElement.closest("[role=dialog]")), `${key} ${i + 1}`).toBe(true);
    }
});

test("a delete dialog starts on Cancel, so Enter deletes nothing", async ({ page, request }) => {
  await open(page, "projects"); // posted by the page: the server refuses changes that come from anywhere else
  const { id } = await page.evaluate(async () => {
    const scenes = [{ id: "s1", narration: "Hi", visual_prompt: "sea", duration: 2, template: "ocean" }];
    const r = await fetch("/api/render/story", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Keep me", storyboard: { title: "Keep me", scenes }, options: { quality: "preview", voice: { provider: "none" } } }) });
    return r.json();
  });
  await expect.poll(async () => (await (await request.get(`/api/jobs/${id}`)).json()).status, { timeout: 90_000 }).toBe("done");
  await open(page, `projects/${id}`);
  await page.getByRole("button", { name: "Delete" }).first().click();
  await expect(page.getByRole("dialog").getByRole("button", { name: "Cancel" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeHidden();
  expect((await request.get(`/api/jobs/${id}`)).status()).toBe(200);
});

test("errors stay until closed, and the same error is shown once", async ({ page }) => {
  await open(page, "create/auto");
  const pick = () => page.locator('input[accept^=".txt"]').setInputFiles({ name: "big.txt", mimeType: "text/plain", buffer: Buffer.alloc(200_001, "a") });
  await pick();
  await pick();
  const toast = page.locator(".toast.error");
  await page.waitForTimeout(9500);
  await expect(toast).toHaveCount(1);
  await toast.getByRole("button", { name: "Close" }).click();
  await expect(toast).toHaveCount(0);
});

for (const [width, height] of [[1440, 900], [1366, 768], [390, 844]])
  test(`Generate reel and its hint are in sight at ${width}x${height}`, async ({ page }, info) => {
    await page.setViewportSize({ width, height });
    await open(page, "create/auto");
    await expect(page.getByRole("button", { name: "Generate reel" })).toBeInViewport({ ratio: 1 });
    await expect(page.getByText("Enter a topic or a script to start.")).toBeInViewport({ ratio: 1 });
    await page.screenshot({ path: process.env.UI_SHOTS ? `${process.env.UI_SHOTS}/generate-${width}.png` : info.outputPath("generate.png") });
  });

test("a new reel starts in the language of the interface", async ({ page }) => {
  await open(page, "create/auto", "km");
  await expect(page.locator(".rs-input select").first()).toHaveValue("km");
});

test("buttons react to a press; tabs do not", async ({ page }) => {
  await open(page, "create/auto");
  const pressed = async (el) => {
    await el.hover();
    await page.mouse.down();
    await page.waitForTimeout(250);
    const v = await el.evaluate((x) => getComputedStyle(x).transform);
    await page.mouse.move(0, 0);
    await page.mouse.up();
    return v;
  };
  expect(await pressed(page.getByRole("button", { name: "Import .txt" }))).toBe("matrix(0.97, 0, 0, 0.97, 0, 0)");
  expect(await pressed(page.getByRole("tab", { name: "Voice" }))).toBe("none");
});