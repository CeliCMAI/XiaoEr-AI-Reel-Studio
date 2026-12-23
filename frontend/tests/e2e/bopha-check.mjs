// Manual check of the offline Khmer voice: node tests/e2e/bopha-check.mjs <scratch folder>
// Needs the voice in data/models/bopha (it is copied, never changed). Starts its own server on port 8196 with an empty
// data folder inside the scratch folder and no way to reach the internet. Never touches the real studio.
import { execFileSync, spawn } from "node:child_process";
import { cpSync, mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import assert from "node:assert/strict";
import { chromium } from "@playwright/test";

const out = process.argv[2];
const data = join(out, `bopha-${Date.now()}`);
mkdirSync(data, { recursive: true });
const root = join(import.meta.dirname, "../../..");
cpSync(join(root, "data/models/bopha"), join(data, "models/bopha"), { recursive: true });
const python = join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const base = "http://127.0.0.1:8196";
const dead = "http://127.0.0.1:9";
const env = { ...process.env, DATA_DIR: data, WORKER_MODE: "embedded", STUDIO_NO_LOGIN: "1", AUTO_PUBLISH_ENABLED: "false", TELEGRAM_BOT_ENABLED: "false",
  EDGE_TTS_ENABLED: "false", OPENVERSE_ENABLED: "false", WIKIMEDIA_ENABLED: "false", OLLAMA_URL: dead, GEMINI_API_KEY: "", MIN_FREE_DISK_GB: "1",
  HTTP_PROXY: dead, HTTPS_PROXY: dead, NO_PROXY: "127.0.0.1,localhost" };
execFileSync(python, ["-c", "from app.config import get_settings; from app.db import migrate, session; s=get_settings(); migrate(s)\nwith session(s) as c: c.execute(\"INSERT INTO studio_users(username,email,full_name,lang,role,enabled,password_hash,created) VALUES('boss','b@example.org','Boss','en','super_admin',1,'x',0)\")"], { cwd: root, env });
const server = spawn(python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8196"], { cwd: root, env, stdio: "ignore" });
let browser;
try {
  for (let i = 0; ; i++) {
    try { if ((await fetch(`${base}/api/health`)).ok) break; } catch { /* starting */ }
    assert(i < 80 && server.exitCode === null, "server did not start");
    await new Promise((r) => setTimeout(r, 500));
  }
  browser = await chromium.launch({ channel: process.env.PW_CHANNEL || "chrome" });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(`${base}/#/voices`);
  const card = page.locator("section.card", { hasText: "Bopha" }).first();
  await card.getByText("works without internet").waitFor();
  await card.screenshot({ path: join(out, "bopha-card.png") });
  await page.goto(`${base}/#/system`);
  const row = page.locator("tr", { hasText: "Offline Khmer voice" });
  if (await row.waitFor({ timeout: 8000 }).then(() => true, () => false)) {
    assert(!/unavailable/i.test(await row.innerText()), await row.innerText());
    console.log("status row:", (await row.innerText()).replace(/\s+/g, " "));
  } else console.log("status row: not on #/system");
  // One-click Reel: the choice appears only for Khmer, and its preview plays
  await page.goto(`${base}/#/create/auto`);
  const language = page.locator("select:has(option[value=km]):has(option[value=en])").first();
  await language.waitFor();
  const select = page.locator("select:has(option[value=voxcpm]):has(option[value=piper])").first();
  await page.getByRole("tab", { name: "Voice" }).click();
  await select.waitFor();
  assert.equal(await select.locator("option[value=bopha]").count(), 0, "not offered for English");
  await language.selectOption("km");
  await select.selectOption("bopha");
  const heard = page.waitForResponse((r) => r.url().includes("/api/tts/preview"), { timeout: 30000 });
  await page.getByRole("button", { name: "Preview voice" }).click();
  assert.equal((await heard).status(), 200);
  await page.screenshot({ path: join(out, "bopha-picker.png") });
  console.log("picker: offered for Khmer only, preview works");
  const made = await page.evaluate(async () => {
    const scenes = ["សួស្តី! សូមស្វាគមន៍មកកាន់វីដេអូរបស់យើង។", "ថ្ងៃនេះ យើងមានការបញ្ចុះតម្លៃ ២៥ ភាគរយ។"].map((narration, i) => ({ id: `s${i + 1}`, narration, visual_prompt: "sea", duration: 3, template: "ocean" }));
    const r = await fetch("/api/render/story", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "km", storyboard: { title: "km", lang: "km", scenes }, options: { quality: "preview", voice: { provider: "bopha", fallback: false } } }) });
    return { status: r.status, body: await r.json() };
  });
  assert(made.status < 300, JSON.stringify(made));
  let job;
  for (let i = 0; i < 120; i++) {
    job = await page.evaluate((j) => fetch(`/api/jobs/${j}`).then((r) => r.json()), made.body.id);
    if (!["queued", "running"].includes(job.status)) break;
    await new Promise((r) => setTimeout(r, 1000));
  }
  assert.equal(job.status, "done", job.message);
  const folder = join(data, "jobs", made.body.id, "out");
  const meta = JSON.parse(readFileSync(join(folder, "metadata.json"), "utf8"));
  assert.equal(meta.providers.voice, "bopha:kh-tts");
  assert.match(readFileSync(join(folder, "CREDITS.txt"), "utf8"), /OpenSLR 42.*CC BY-SA 4\.0/);
  console.log("render:", meta.duration, "s |", meta.caption_timing, "| audio:", job.result.verify.has_audio);
  console.log("folder:", folder);
  assert.deepEqual(errors, []);
  console.log("OK: offline Khmer voice");
} finally {
  await browser?.close();
  if (server.exitCode !== null) { /* already stopped */ } else if (process.platform === "win32") execFileSync("taskkill", ["/PID", String(server.pid), "/T", "/F"], { stdio: "ignore" });
  else server.kill();
}
