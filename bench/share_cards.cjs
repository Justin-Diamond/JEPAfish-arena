// Render the link preview and Instagram Story with Playwright and qrcode-terminal.
// Both dependencies are only needed for the artwork, never in the browser app.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const QRCode = require("qrcode-terminal/vendor/QRCode");
const levels = require("qrcode-terminal/vendor/QRCode/QRErrorCorrectLevel");
// --minnow writes separate share and Story copies. Keep the original artwork.
const minnow = process.argv.includes("--minnow");
const ratings = require("../family-summary.json").rated.variantRatings;
const field = require("../public/arena384/family-field.json");
const match = {test:981, opponent:"Stockfish 19", setting:2400};
const game = field.matches.find(m => m.id === match.test);
const player = field.rows.find(row => row.name === game.base);
assert.equal(game.dev, match.opponent + " (" + match.setting + ")");
assert.deepEqual([game.w, game.d, game.l], [10, 8, 82]);
assert.equal(field.calibration.source, "CCI E1 LTC");
const digits = n => n.toLocaleString("en-US");
const site = "https://jepafish.com/";
// Size of JEPAfish.exe in the Windows x64 v0.1.0 release, excluding the
// separate README and licenses. The Arena uses a different build.
const executableMB = (1_262_080 / 1_000_000).toFixed(2);
const qr = new QRCode(-1, levels.M);
qr.addData(site);
qr.make();
const width = qr.getModuleCount() + 8;
const modules = qr.modules.map((row, y) => row.map((ink, x) =>
  ink ? `M${x+4},${y+4}h1v1h-1z` : "").join("")).join("");
const root = path.join(__dirname, "../public");
const base64 = name => fs.readFileSync(path.join(root, name)).toString("base64");
const content = `<!DOCTYPE html><meta charset="UTF-8">
<style>
@font-face {font-family:Inter;src:url("data:font/woff2;base64,${base64("site-nav-inter.woff2")}") format("woff2");font-weight:100 900}
*{box-sizing:border-box}
body{margin:0; font-family:Inter,sans-serif;color:#191610;background:#fdf2dc}
main{height:100vh;display:grid;grid-template-columns:605px 1fr;align-items:center;position:relative}
main:before{content:"";position:absolute;inset:0;background:conic-gradient(#d6a35126 25%,transparent 0 50%,#d6a35126 0 75%,transparent 0) 0 0 / 156px 156px;mask-image:linear-gradient(100deg,black,transparent 47%);z-index:-1}
img{display:block;width:564px;margin:24px 0 0 39px}
article{width:589px;margin-left:10px}
header{display:flex;align-items:center;gap:12px;font-size:21px;text-transform:uppercase;font-weight:730;letter-spacing:.032em;white-space:nowrap}
header:before{content:"";display:inline-block;height:5px;width:42px;background:#ed9400}
h1{font:700 118px/1.05 Georgia,serif;letter-spacing:-.05em;margin:6px 0 12px -4px}
i{color:#ad5803;font-weight:400;letter-spacing:-.055em;margin-left:.044em}
p{font-size:27px;letter-spacing:-.032em;font-weight:480;line-height:1.22;margin:0 0 18px;text-wrap:balance;color:#3b3023}
p strong{display:block;font-size:1.1em;font-weight:755;color:#191610;letter-spacing:-.04em;margin-bottom:5px}
section{display:flex;align-items:stretch;border-block:2px solid #291f1445;padding:16px 0 17px;gap:29px}
section div{display:flex;flex-direction:column;gap:6px;white-space:nowrap}
section div+div{border-left:2px solid #291f1445;padding-left:30px}
b{font-size:48px;line-height:1.1;font-weight:730;letter-spacing:-.045em}
small{font-size:21px;font-weight:560;letter-spacing:-.035em}
footer{display:flex;align-items:center;justify-content:space-between;margin-top:10px}
a{display:flex;align-items:center;gap:16px;color:#191610;text-decoration:none;font-size:34px;font-weight:740;letter-spacing:-.045em}
a svg{padding:9px;background:#ffaf06;width:46px;height:46px;border-radius:50%}
.qr{fill:#191610;width:${3*width}px;display:block;margin-right:-12px;shape-rendering:crispEdges}
@media (orientation:portrait){
main{display:flex;flex-direction:column;justify-content:center}
main:before{background-size:200px 200px;mask-image:linear-gradient(black,transparent 51%,transparent 86%,#0006)}
img{width:524px;margin:0 0 10px 28px}
article{width:898px;text-align:center;margin:0}
header{font-size:29px;justify-content:center;gap:18px}
header:after{content:"";width:42px;height:5px;background:#ed9400}
h1{font-size:178px;margin:12px 0 22px}
p{font-size:42px;margin:0 0 35px}
section{justify-content:center;gap:46px;padding:30px 0 31px}
section div+div{padding-left:47px}
b{font-size:72px}
small{font-size:32px}
footer{justify-content:center;gap:22px;margin-top:32px}
a{font-size:57px;gap:24px}
a svg{width:70px;height:70px;padding:13px}
.qr{width:${5*width}px;margin:0}
}
.minnow header{font-size:22px;letter-spacing:-.025em;text-transform:none;gap:13px}
.minnow header:before,.minnow header:after{display:none}
.minnow header span{color:#bc6300}
.minnow h1{font-size:100px;margin:18px 0 16px -4px}
.minnow p{font-size:29px;margin-bottom:24px}
.minnow strong{font-size:35px;margin-bottom:10px}
.minnow section{gap:42px}
.minnow section div+div{padding-left:42px}
.minnow b{font-size:52px}
.minnow small{font-size:22px}
@media (orientation:portrait){
  .minnow header{font-size:32px;justify-content:center;gap:18px}
  .minnow h1{font-size:155px;margin:22px 0 32px}
  .minnow p{font-size:44px;margin-bottom:44px}
  .minnow strong{font-size:55px;margin-bottom:18px}
  .minnow b{font-size:76px}
  .minnow small{font-size:34px}
}
</style>
<main>
<img src="data:image/png;base64,${base64("jepafish-paper.png")}" alt="">
<article>
<header>${digits(player.parameters)} parameters · ${executableMB} MB DOWNLOAD</header>
<h1>JEPA<i>fish</i></h1>
<p><strong>Tiny engine. Tough opponent.</strong>JEPAfish learns to evaluate chess positions by predicting future board features during training. Twelve neurons per side track named chess concepts.</p>
<section>
<div><b>${digits(player.elo)}</b><small>Est. Arena Elo</small></div>
<div><b>${game.l}W &nbsp;${game.d}D &nbsp;${game.w}L</b><small>vs. ${match.opponent} (${digits(match.setting)} setting)</small></div>
</section>
<footer>
<a href="${site}">jepafish.com<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M4 20L20 4M5 4H20V19"/></svg></a>
<svg class="qr" viewBox="0 0 ${width} ${width}"><path d="${modules}"/></svg>
</footer></article></main>`;

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_BIN || undefined});
  try {
    for (const [name, w, h] of [["share",1280,640],["story",1080,1920]]) {
      const page = await browser.newPage({viewport:{width:w,height:h}});
      const artwork = minnow ? content.replace(/<header>[\s\S]*?<footer>/, `
<header>9,253 Params <span>•</span> 20k Training games <span>•</span> 179 kB download</header>
<h1>JEPA<i>minnow</i></h1>
<p><strong>Tiny Engine. Tough Opponent.</strong>Using a JEPA predictor to improve NNUE evaluation with smaller networks and less data.</p>
<section>
<div><b>${digits(ratings.JEPAminnow)}</b><small>JEPAminnow Arena Elo</small></div>
<div><b>${digits(ratings["NNUE Minnow Benchmark"])}</b><small>Matched NNUE Arena Elo</small></div>
</section>
<footer>`).replace("<article>", '<article class="minnow">') : content;
      await page.setContent(artwork);
      await page.evaluate(async () => {
        await document.fonts.ready;
        await document.images[0].decode();
      });
      const margins = await page.evaluate(() => {
        const a = document.querySelector("img").getBoundingClientRect();
        const b = document.querySelector("article").getBoundingClientRect();
        return [Math.min(a.top,b.top), innerHeight - Math.max(a.bottom,b.bottom), innerWidth - b.right];
      });
      console.log(name, "margins", margins);
      assert(margins.every(n => n > 0));
      assert(await page.evaluate(() => {
        const label = document.querySelector("header");
        return label.scrollWidth <= label.clientWidth && label.offsetHeight < parseFloat(getComputedStyle(label).fontSize) * 1.6;
      }), "Keep the parameter count and executable size on one line");
      const card = path.join(root,"logos",(minnow ? "jepaminnow-" : "jepafish-")+name+".png");
      await page.screenshot({path:card});
      if (!minnow && name === "share") {
        fs.copyFileSync(card, path.join(root, "logos", "jepafish-arena-" + player.elo + ".png"));
      }
    }
  } finally {
    await browser.close();
  }
})().catch(e => {console.error(e);process.exitCode=1;});
