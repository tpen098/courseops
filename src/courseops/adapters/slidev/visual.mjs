// Render a built Slidev deck in a browser and report layout problems as JSON.
//
// Usage: node visual.mjs SITE_DIR SHOTS_DIR WIDTH HEIGHT
// Runs from the course's slides folder and loads Playwright from its own
// node_modules, so the toolkit installs nothing. Prints one JSON document on
// stdout; exits 3 when Playwright or its browser is missing.
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, statSync } from "node:fs";
import { extname, join, normalize, resolve, sep } from "node:path";

const [site, shots, width, height] = process.argv.slice(2);
const root = resolve(site);
const types = {
  ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript",
  ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".json": "application/json",
  ".woff2": "font/woff2", ".woff": "font/woff",
};

let chromium;
try {
  const require = createRequire(join(process.cwd(), "package.json"));
  ({ chromium } = require("playwright-chromium"));
} catch {
  try {
    const require = createRequire(join(process.cwd(), "package.json"));
    ({ chromium } = require("playwright"));
  } catch {
    console.error("Playwright is not installed in the slides folder: add playwright-chromium");
    process.exit(3);
  }
}

// Serve the built site, sending index.html for routes such as /3 and 404 for
// missing files, so a missing image shows as one.
const server = createServer((request, response) => {
  const path = decodeURIComponent(new URL(request.url, "http://x").pathname);
  let file = normalize(join(root, path));
  if (!file.startsWith(root + sep) && file !== root) {
    response.writeHead(403).end();
    return;
  }
  if (!existsSync(file) || statSync(file).isDirectory()) {
    if (extname(path)) {
      response.writeHead(404).end();  // a missing file, not a route
      return;
    }
    file = join(root, "index.html");
  }
  response.writeHead(200, { "content-type": types[extname(file)] ?? "application/octet-stream" });
  response.end(readFileSync(file));
});
await new Promise((done) => server.listen(0, "127.0.0.1", done));
const base = `http://127.0.0.1:${server.address().port}`;

let browser;
try {
  browser = await chromium.launch();
} catch (error) {
  console.error(`cannot launch the browser: ${error.message.split("\n")[0]}`);
  server.close();
  process.exit(3);
}

const page = await browser.newPage({ viewport: { width: Number(width), height: Number(height) } });
let errors = [];
page.on("pageerror", (error) => errors.push(`script error: ${error.message.split("\n")[0]}`));
page.on("console", (message) => {
  if (message.type() === "error") errors.push(`console error: ${message.text().slice(0, 200)}`);
});
page.on("response", (response) => {
  if (response.status() >= 400) errors.push(`failed to load ${new URL(response.url()).pathname} (${response.status()})`);
});
page.on("requestfailed", (request) => errors.push(`failed to load ${new URL(request.url()).pathname}`));

async function open(number) {
  errors = [];
  await page.goto(`${base}/${number}`, { waitUntil: "networkidle" });
  await page.waitForSelector("#slide-content", { timeout: 15000 });
  await page.evaluate(() => document.fonts?.ready);
}

// A static build exposes no slide count, but its overview page renders every
// slide with a data-slidev-no attribute.
async function countSlides() {
  for (const route of ["overview", "print"]) {
    try {
      await page.goto(`${base}/${route}`, { waitUntil: "networkidle" });
      await page.waitForSelector("[data-slidev-no]", { timeout: 15000 });
      const total = await page.evaluate(() =>
        Math.max(...[...document.querySelectorAll("[data-slidev-no]")].map((e) => Number(e.dataset.slidevNo) || 0)),
      );
      if (total > 0) return total;
    } catch {
      // try the next route
    }
  }
  return null;
}

function measure() {
  const canvas = document.querySelector("#slide-content");
  const box = canvas.getBoundingClientRect();
  const overflow = [];
  const describe = (element) =>
    element.tagName.toLowerCase() +
    (element.className && typeof element.className === "string"
      ? "." + element.className.trim().split(/\s+/).slice(0, 2).join(".")
      : "");
  for (const element of canvas.querySelectorAll("*")) {
    const style = getComputedStyle(element);
    if (style.display === "none" || style.visibility === "hidden" || style.position === "fixed") continue;
    const rect = element.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    const right = rect.right - box.right;
    const bottom = rect.bottom - box.bottom;
    if (right > 1 || bottom > 1) {
      overflow.push(`${describe(element)} extends ${Math.round(Math.max(right, bottom))}px past the slide`);
    } else if (
      ["PRE", "CODE", "TABLE"].includes(element.tagName) &&
      (element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1) &&
      element.clientWidth > 0
    ) {
      overflow.push(`${describe(element)} content is cut off inside its box`);
    }
  }
  const missing = [...canvas.querySelectorAll("img")]
    .filter((image) => image.complete && image.naturalWidth === 0)
    .map((image) => image.getAttribute("src"));
  return { overflow: [...new Set(overflow)].slice(0, 5), missing_images: missing };
}

const report = { slides: [] };
try {
  const total = await countSlides();
  if (!total) throw new Error("cannot read the number of slides from the built deck");
  await open(1);
  for (let number = 1; number <= total; number++) {
    if (number > 1) await open(number);
    const found = await page.evaluate(measure);
    const entry = { number, ...found, errors: [...new Set(errors)].slice(0, 5), screenshot: null };
    if (entry.overflow.length || entry.missing_images.length || entry.errors.length) {
      mkdirSync(shots, { recursive: true });
      entry.screenshot = join(shots, `${number}.png`);
      await page.locator("#slide-content").screenshot({ path: entry.screenshot });
    }
    report.slides.push(entry);
  }
} catch (error) {
  report.failure = error.message.split("\n")[0];
}
await browser.close();
server.close();
process.stdout.write(JSON.stringify(report) + "\n");
