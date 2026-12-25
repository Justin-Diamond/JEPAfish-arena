// Capture only the study's graphics. Word headings, text, annotations and data tables stay editable.
const {chromium} = require("playwright");
const fs = require("node:fs"), path = require("node:path");
const {pathToFileURL} = require("node:url");
const root = path.resolve(__dirname,"..");
const out = path.join(root,"tmp","study-word");
(async function () {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROME_BIN || undefined});
  try {
    fs.mkdirSync(out,{recursive:true});
    const page = await browser.newPage({viewport:{width:1100,height:1000},deviceScaleFactor:2.5});
    await page.goto(process.env.STUDY_URL || pathToFileURL(path.join(root,"public","JEPAfish-Study.html")).href);
    await page.evaluate(()=>document.fonts.ready);
    const figures=page.locator("main .diagram, main .bars, main figure > svg, main .scaling svg, main .slope svg");
    for (const [i,figure] of (await figures.all()).entries()){
      await figure.screenshot({path:path.join(out,`figure-${i}.png`)});
    }
    fs.writeFileSync(path.join(out,'figure-source.txt'),require("node:crypto").createHash("sha256").update(fs.readFileSync(path.join(root,'public','JEPAfish-Study.html'))).digest("hex"));
    console.log('Captured',await figures.count(),'study graphics');
    // Render local artwork, but make every site link usable outside the checkout.
    const site = process.env.ARENA_URL || "https://jepafish.com/";
    await page.evaluate(async base => {
      await Promise.all([...document.images].map(img=>img.decode()));
      for(const link of document.querySelectorAll("a[href]")) {
        if(link.getAttribute("href").startsWith("#")) continue;
        link.href = new URL(link.getAttribute("href"), base).href;
      }
    }, new URL("JEPAfish-Study.html", site).href);
    const destination = path.join(root, "output", "pdf", "JEPAfish-Study.pdf");
    fs.mkdirSync(path.dirname(destination),{recursive:true});
    await page.emulateMedia({media:"print"});
    await page.pdf({path:destination,preferCSSPageSize:true,printBackground:true,tagged:true,outline:true});
    console.log("Saved",destination);
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
