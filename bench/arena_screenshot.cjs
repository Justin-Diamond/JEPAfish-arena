// Capture Figure 7 from the real replay. Run with a local Arena server on 5180.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_BIN || undefined });
  const proof = path.resolve(__dirname, "../output/playwright");
  fs.mkdirSync(proof, {recursive: true});
  try {
    const page = await browser.newPage({viewport: {width: 1420, height: 1260}, deviceScaleFactor: 2});
    const base = process.env.ARENA_PREVIEW || "http://127.0.0.1:5180/";
    assert(["localhost", "127.0.0.1"].includes(new URL(base).hostname));
    await page.goto(new URL("?test=632&game=1&ply=24&overview=1&feature=192", base).href);
    const click = name => page.getByRole("button", {name, exact:true}).click();
    await click("Move Neurons");
    await click("Move up");
    await click("Concepts");
    await click("Minimize piece heatmap");
    await click("Pin neuron");
    await page.mouse.move(0,0);
    await page.evaluate(() => document.fonts.ready);
    const panel = page.locator(".game-features");
    const metrics = panel.locator(".fm-metrics");
    await metrics.getByRole("button", {name:/^JEPA \+4 76.5/}).waitFor();
    await metrics.getByRole("button", {name:/^Search \+6 85.6/}).waitFor();
    assert.equal(await panel.getByLabel("Inspect neuron").inputValue(), "191");
    const columns = page.locator(".review-column");
    assert.equal(await columns.count(), 3);
    await columns.evaluateAll(cols => cols.forEach(column => column.scrollTo(0,0)));
    await page.evaluate(() => window.scrollTo(0,0));
    const grid = await page.locator(".review-grid").boundingBox();
    const top = await page.locator(".dashboard-options").boundingBox();
    const selection = await panel.locator(".fm-selection").boundingBox();
    const values = await metrics.boundingBox();
    const bottom = await panel.boundingBox();
    assert(bottom.y + bottom.height < grid.y + grid.height);
    for (const [name,clip] of [
      ["arena-study", {x:0, y:top.y-10, width:1420, height:grid.y+grid.height-top.y+10}],
      ["arena-neuron", {x:selection.x-10, y:selection.y-10, width:selection.width+20,
                        height:values.y+values.height-selection.y+20}],
    ]) {
      for (const scale of ["device","css"]) {
        const dir = scale === "css" ? proof : path.resolve(__dirname,"../public");
        await page.screenshot({clip, scale, animations:"disabled",path:path.join(dir, name+".png")});
      }
      console.log(name, clip);
    }
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode=1;});
