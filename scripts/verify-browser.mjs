import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const [auditFile, sitePath, resultFile] = process.argv.slice(2);
assert(auditFile && sitePath && resultFile, "Expected audit.html, site directory, and result.json");
const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 390, height: 844 } });

try {
  const page = await context.newPage();
  await page.goto(pathToFileURL(resolve(auditFile)).href);
  await page.waitForFunction(() => Boolean(window.literaryBrowserAudit), null, { timeout: 180_000 });
  const result = await page.evaluate(() => window.literaryBrowserAudit);
  await writeFile(resultFile, JSON.stringify(result));
  assert(result.results.every(row => !row.differences.length), "The literary browser audit found differences.");

  const home = pathToFileURL(resolve(sitePath, "index.html")).href;
  const siteRoot = resolve(sitePath);
  await page.goto(home);
  assert.equal(await page.locator("main h1").textContent(), "Octavian Petrescu");
  assert.equal(await page.locator("main time").count(), 0);

  const index = page.getByRole("link", { name: "Explorează poeziile" });
  await index.click();
  assert.equal(await page.locator("main h1").textContent(), "Index cronologic");
  assert.equal(await page.locator("[data-default-content] > .entries").count(), 1);
  const indexLinks = page.getByRole("navigation", { name: "Indexuri" }).getByRole("link");
  assert.deepEqual(await indexLinks.allTextContents(), ["Index cronologic", "Index alfabetic"]);
  const search = page.getByRole("searchbox");
  await search.fill("bleah-aleator-test-fara-rezultate");
  assert.equal(await page.getByRole("status").innerText(), "Niciun rezultat.");
  const catalogScript = await readFile(resolve(siteRoot, "assets/catalog.js"), "utf8");
  const catalog = JSON.parse(catalogScript.trim().slice("window.literaryCatalog=".length, -1));
  assert.equal(await page.locator("[data-default-content] a.row").count(), catalog.length);
  const target = catalog[0];
  await search.fill(target[1].normalize("NFD").replace(/\p{M}/gu, "").trim());
  const byTitle = page.locator("[data-search-results] .row").filter({ hasText: target[1].trim() });
  assert(await byTitle.count());
  assert.equal(await page.locator("[data-search-results] time").count(), 0);
  await search.fill("salbaticele stanci");
  assert.equal(await page.locator("[data-search-results] .row-title").filter({ hasText: "AKHTAMAR" }).count(), 1);
  await search.press("Escape");
  assert.equal(await search.inputValue(), "");
  assert.equal(await page.locator("[data-default-content] a.row:visible").count(), catalog.length);

  const theme = page.getByRole("button", { name: "Temă întunecată" });
  const before = await theme.getAttribute("aria-pressed");
  await theme.click();
  assert.notEqual(await theme.getAttribute("aria-pressed"), before);

  const indexUrl = page.url();
  await page.locator("[data-default-content] a.row").first().click();
  assert.notEqual(page.url(), indexUrl);
  const start = page.url();
  await page.getByRole("link", { name: "Lectură aleatorie" }).click();
  assert.notEqual(page.url(), start);
  assert(await page.locator("[data-literary-title]").count());

  const noJs = await browser.newContext({ javaScriptEnabled: false });
  try {
    const poem = await noJs.newPage();
    await poem.goto(pathToFileURL(resolve(siteRoot, target[0])).href);
    assert(await poem.locator("[data-literary-body]").textContent());
  } finally {
    await noJs.close();
  }
} finally {
  await browser.close();
}
