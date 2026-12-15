import { chromium } from "playwright";
import { spawn } from "node:child_process";
import process from "node:process";

const server = spawn("npm", ["run", "preview", "--", "--host", "127.0.0.1", "--port", "4173", "--strictPort"], { stdio: "inherit", shell: process.platform === "win32" });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let browser;
try {
  let ready = false;
  for (let i = 0; i < 30; i++) {
    try { const response = await fetch("http://127.0.0.1:4173/alk3ndi-downloader/"); if (response.ok) { ready = true; break; } } catch {}
    await sleep(1000);
  }
  if (!ready) throw new Error("Vite preview server did not become ready");
  browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("http://127.0.0.1:4173/alk3ndi-downloader/", { waitUntil: "networkidle" });
  if (!(await page.getByText("ALK3NDI", { exact: false }).count())) throw new Error("Brand is not visible");
  if (!(await page.getByRole("button", { name: /Video Downloader|تحميل الفيديو/ }).count())) throw new Error("Video tab is missing");
  await page.getByRole("button", { name: /GIF Downloader|تحميل GIF/ }).click();
  if (!(await page.getByText(/GIF OR POST LINK|رابط GIF أو المنشور/).count())) throw new Error("GIF form did not switch");
  await page.getByRole("button", { name: /العربية|English/ }).click();
  if (!(await page.locator("main[dir='rtl']").count())) throw new Error("Arabic language toggle did not apply RTL layout");
  if (errors.length) throw new Error("Browser errors: " + errors.join(" | "));
  console.log("SMOKE TEST PASSED: page loads, video/GIF tabs switch, language toggle works, no browser runtime errors.");
} finally {
  if (browser) await browser.close();
  server.kill();
}
