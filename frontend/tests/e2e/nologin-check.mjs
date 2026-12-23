// Manual check of STUDIO_NO_LOGIN=1 and the default watermark: node tests/e2e/nologin-check.mjs <scratch folder>
// Starts its own server on port 8198 with an empty data folder inside the scratch folder. Never touches the real studio.
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import assert from "node:assert/strict";
import { chromium } from "@playwright/test";

const out = process.argv[2];
const data = join(out, `nologin-${Date.now()}`);
mkdirSync(data, { recursive: true });
const root = join(import.meta.dirname, "../../..");
const python = join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const base = "http://127.0.0.1:8198";
const env = { ...process.env, DATA_DIR: data, WORKER_MODE: "embedded", STUDIO_NO_LOGIN: "1", AUTO_PUBLISH_ENABLED: "false", TELEGRAM_BOT_ENABLED: "false",
  EDGE_TTS_ENABLED: "false", OPENVERSE_ENABLED: "false", WIKIMEDIA_ENABLED: "false", OLLAMA_URL: "http://127.0.0.1:9", GEMINI_API_KEY: "", MIN_FREE_DISK_GB: "1" };
execFileSync(python, ["-c", "from app.config import get_settings; from app.db import migrate, session; s=get_settings(); migrate(s)\nwith session(s) as c: c.execute(\"INSERT INTO studio_users(username,email,full_name,lang,role,enabled,password_hash,created) VALUES('boss','b@example.org','Boss','en','super_admin',1,'x',0)\")"], { cwd: root, env });
const server = spawn(python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8198"], { cwd: root, env, stdio: "ignore" });
let browser;
try {
  for (let i = 0; ; i++) {
    try { if ((await fetch(`${base}/api/health`)).ok) break; } catch { /* starting */ }
    assert(i < 80, "server did not start");
    await new Promise((r) => setTimeout(r, 500));
  }
  browser = await chromium.launch({ channel: process.env.PW_CHANNEL || "chrome" });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  // a draft from before the default watermark existed
  await page.addInitScript(() => { if (!localStorage.getItem("xiaoer.watermark.v2")) localStorage.setItem("xiaoer.draft.auto", JSON.stringify({ topic: "old", options: { brand: { watermark_text: "", position: "top-right" } } })); });
  await page.goto(base);
  await page.locator(".topbar").waitFor();
  assert.equal(await page.locator(".auth-card").count(), 0, "login form is gone");
  assert.equal(await page.locator(".logout-label").count(), 0, "log out is gone");
  assert.equal(await page.locator(".side-credit").innerText(), "Power by NEKOFLY");
  assert.equal(await page.evaluate(() => JSON.parse(localStorage.getItem("xiaoer.draft.auto")).options.brand.watermark_text), "Power by NEKOFLY");
  await page.locator(".profile button").first().click();
  assert.equal(await page.getByText("Account and security").count(), 0, "account and license menu is gone");
  await page.screenshot({ path: join(out, "nologin.png") });
  // a real render through the interface's own session; no watermark in the request: the default is used
  const made = await page.evaluate(async () => {
    const scene = { id: "s1", narration: "Watermark check", visual_prompt: "sea", duration: 2, template: "ocean" };
    const r = await fetch("/api/render/story", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "wm", storyboard: { title: "wm", scenes: [scene] }, options: { quality: "preview", voice: { provider: "none" } } }) });
    return { status: r.status, body: await r.json() };
  });
  assert(made.status < 300, JSON.stringify(made));
  const id = made.body.id;
  let job;
  for (let i = 0; i < 80; i++) {
    job = await page.evaluate((j) => fetch(`/api/jobs/${j}`).then((r) => r.json()), id);
    if (!["queued", "running"].includes(job.status)) break;
    await new Promise((r) => setTimeout(r, 1000));
  }
  assert.equal(job.status, "done", job.message);
  const mp4 = job.outputs.map((o) => (typeof o === "string" ? o : o.name || o.url)).find((f) => f.endsWith(".mp4")).split("/").at(-1);
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-ss", "1", "-i", join(data, "jobs", id, "out", mp4), "-frames:v", "1", join(out, "watermark.png")]);
  assert.deepEqual(errors, []);
  console.log("OK: no login, no licenses, watermark in the menu, old draft and video");
} finally {
  await browser?.close();
  if (process.platform === "win32") execFileSync("taskkill", ["/PID", String(server.pid), "/T", "/F"], { stdio: "ignore" });
  else server.kill();
}
