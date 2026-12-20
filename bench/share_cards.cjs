// Render the link preview and Instagram Story with Playwright and qrcode-terminal.
// Both dependencies are only needed for the artwork, never in the browser app.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const QRCode = require("qrcode-terminal/vendor/QRCode");
const levels = require("qrcode-terminal/vendor/QRCode/QRErrorCorrectLevel");
const field = require("../public/arena384/field.json");
const match = require("../public/study-data/stockfish-2400.json");
const game = field.matches.find(m => m.id === match.test);
const player = field.rows.find(row => row.name === game.dev);
assert.equal(game.base, match.opponent + " (" + match.setting + ")");
assert.deepEqual([game.w, game.d, game.l], [match.wins, match.draws, match.losses]);
assert.equal(match.conditions.UCI_LimitStrength, true);
const digits = n => n.toLocaleString("en-US");
const site = "https://jepafish.com/";
// Size of JEPAfish.exe in the Windows x64 v0.1.0 release, excluding the
// separate README and licenses. The Arena uses a different build.
const executableMB = (1_460_736 / 1_000_000).toFixed(2);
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
p{font-size:29px;letter-spacing:-.032em;font-weight:480;line-height:1.22;margin:0 0 18px;text-wrap:balance;color:#3b3023}
p strong{display:block;font-size:1.1em;font-weight:755;color:#191610;letter-spacing:-.04em;margin-bottom:5px}
section{display:flex;align-items:stretch;border-block:2px solid #291f1445;padding:16px 0 17px;gap:29px}
section div{display:flex;flex-direction:column;gap:6px;white-space:nowrap}
section div+div{border-left:2px solid #291f1445;padding-left:30px}
b{font-size:48px;line-height:1.1;font-weight:730;letter-spacing:-.045em}
small{font-size:21px;font-weight:560;letter-spacing:-.035em}
footer{display:flex;align-items:center;justify-content:space-between;margin-top:10px}
.scope{display:block;max-width:450px;margin-top:7px;font-size:16px;font-weight:480;line-height:1.24;color:#604d37;letter-spacing:-.01em;text-wrap:pretty}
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
.scope{max-width:620px;font-size:25px;margin-top:16px;text-align:left}
a{font-size:57px;gap:24px}
a svg{width:70px;height:70px;padding:13px}
.qr{width:${5*width}px;margin:0}
}
</style>
<main>
<img src="data:image/png;base64,${base64("jepafish-paper.png")}" alt="">
<article>
<header>${digits(player.parameters)} parameters · ${executableMB} MB Windows EXE</header>
<h1>JEPA<i>fish</i></h1>
<p><strong>Tiny engine. Tough opponent.</strong>The first chess engine to use a single JEPA predictor to train NNUE evaluation and guide alpha-beta search.*</p>
<section>
<div><b>${digits(player.elo)}</b><small>Arena Elo</small></div>
<div><b>${game.w}W &nbsp;${game.d}D &nbsp;${game.l}L</b><small>vs. ${match.opponent} (${digits(match.setting)} setting)</small></div>
</section>
<footer>
<div><a href="${site}">jepafish.com<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M4 20L20 4M5 4H20V19"/></svg></a>
<span class="scope">* Among public engines reviewed that set search windows from predicted changes in NNUE features.</span></div>
<svg class="qr" viewBox="0 0 ${width} ${width}"><path d="${modules}"/></svg>
</footer></article></main>`;

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_BIN || undefined});
  try {
    for (const [name, w, h] of [["share",1280,640],["story",1080,1920]]) {
      const page = await browser.newPage({viewport:{width:w,height:h}});
      await page.setContent(content);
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
      await page.screenshot({path:path.join(root,"logos","jepafish-"+name+".png")});
    }
  } finally {
    await browser.close();
  }
})().catch(e => {console.error(e);process.exitCode=1;});
