// Publish only the portable client and public, pre-verified results.
import { build } from "vite";
import { readdirSync, statSync, readFileSync, cpSync, writeFileSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import assert from "node:assert/strict";
import {
  archivePage,
  archivePlayers,
  leaderboardRows,
  parse,
  tournamentMatches,
} from "./games.js";
import { projectedLine } from "./preview.js";
import { arenaCatalogue } from "./replay-archive.js";

// Only the official batches referenced below belong in the published site.
const assets = new Set();
function read(name, root = "official") {
  const file = root + "/" + name + ".bin";
  if (!root.startsWith("public/")) assets.add(file);
  return JSON.parse(gunzipSync(readFileSync(file)));
}
const { tests, weights } = read("index");
const games = read("games");
const data = JSON.parse(readFileSync("championship.json", "utf8"));
const field = new Set(
  Object.keys(JSON.parse(readFileSync("bench/field.json", "utf8"))),
);
const roster = new Set(["JEPAfish", "Benchmark NNUE", ...field]);
const pairs = (n) => (n * (n - 1)) / 2;
assert(data.final && data.rows.length === roster.size);
assert.deepEqual(new Set(data.rows.map((r) => r.name)), roster);
assert.equal(data.matches.length, roster.size - 1);
assert.equal(data.benchmarkMatches.length, field.size);
assert.equal(data.rivalMatches.length, pairs(field.size));
assert(data.matches.every((m) => m.dev === "JEPAfish"));
assert(
  data.benchmarkMatches.every(
    (m) => m.dev === "Benchmark NNUE" && field.has(m.name),
  ),
);
assert(data.rivalMatches.every((m) => field.has(m.dev) && field.has(m.name)));
const matches = tournamentMatches(data);
const ids = new Set(matches.map((m) => m.id));
assert.equal(ids.size, matches.length);
assert(!ids.has(82));
assert.equal(tests.length, matches.length);
assert.equal(games.length, pairs(roster.size) * 100);
assert.equal(
  new Set(matches.map((m) => JSON.stringify([m.dev, m.name].sort()))).size,
  pairs(roster.size),
);
assert.equal(
  games.length,
  matches.reduce((n, m) => n + m.games, 0),
);
assert(
  ["large-fish.nnue", "JEPAfish-v1.nnue"].includes(
    read("benchmark")["24/chosen"].model,
  ),
);
const historic = read("historic");
assert.equal(historic.testId, 82);
assert.equal(historic.gameNumber, 81);
assert(historic.pgn.includes('[White "JEPAfish"]'));
assert(historic.pgn.includes('[Black "Stockfish 19"]'));
assert(historic.pgn.includes('[Result "1-0"]'));
assert(historic.changes.length > 62);
assert.equal(read("examples")["62/chosen"].model, "flex6.nnue");
for (const path of [
  "engine/JEPAfish-v1.nnue",
  "engine/JEPAfish-v1.nnue.pred",
  "opponents/hq-baseline.nnue",
]) {
  const bytes = readFileSync("public/" + path);
  assert.equal(
    createHash("sha256").update(bytes).digest("hex"),
    weights[path],
    path,
  );
}
const seen = new Set();
const players = archivePlayers(tests);
assert.deepEqual(new Set(players.values()), roster);
const rankOrder = leaderboardRows(data, "all").map((row) => row.name);
for (const [key, player] of players) {
  const table = leaderboardRows(data, key);
  assert.deepEqual(table.map((row) => row.name), rankOrder);
  const summary = table.find((row) => row.summary);
  const rows = table.filter((row) => !row.summary);
  assert.equal(rows.length, roster.size - 1);
  assert(summary.summary && summary.name === player);
  assert.equal(summary.games, (roster.size - 1) * 100);
  assert.equal(archivePage({ tests, games }, key, 0).total, summary.games);
  for (const key of ["games", "w", "d", "l"])
    assert.equal(
      summary[key],
      rows.reduce((sum, m) => sum + m[key], 0),
    );
  for (const row of rows) {
    assert(ids.has(row.replay));
    assert.equal(row.games, 100);
    seen.add(row.replay);
  }
}
assert.deepEqual(seen, ids);

function verifyReplays(tests, games, matches, root) {
  const ids = new Set(matches.map((m) => m.id));
  assert.equal(ids.size, matches.length);
  const byId = new Map(games.map((game) => [game.id, game]));
  assert.equal(byId.size, games.length);
  for (const t of tests) {
    assert(ids.delete(t.id));
    const m = matches.find((match) => match.id === t.id);
    assert(
      m.verified && t.games === m.games && t.base === m.name && t.dev === m.dev,
    );
    const results = { w: 0, d: 0, l: 0 };
    const pgns = [];
    for (let n = 0; n < t.games; n += 10) {
      const chunk = read(t.id + "-" + n / 10, root);
      assert.equal(chunk.length, 10);
      for (const { testId, gameNumber, pgn, changes } of chunk) {
        const key = testId + "-" + gameNumber,
          game = byId.get(key);
        assert(
          game && testId === t.id && gameNumber > n && gameNumber <= n + 10,
        );
        assert(
          pgn.includes('[Result "' + game.result + '"]') && changes.length > 0,
        );
        assert.equal(game.names[(gameNumber - 1) % 2], t.dev);
        assert.equal(game.names[gameNumber % 2], t.base);
        assert(pgn.includes('[White "' + game.names[0] + '"]'));
        assert(pgn.includes('[Black "' + game.names[1] + '"]'));
        pgns.push(pgn.trim());
        results[
          game.result === "1/2-1/2"
            ? "d"
            : (game.result === "1-0") === (gameNumber % 2 === 1)
              ? "w"
              : "l"
        ]++;
        byId.delete(key);
      }
    }
    for (const k of ["w", "d", "l"]) assert.equal(results[k], m[k]);
    if (m.pgnSha256)
      assert.equal(
        createHash("sha256")
          .update(pgns.join("\n\n") + "\n")
          .digest("hex"),
        m.pgnSha256,
      );
  }
  assert.equal(byId.size, 0);
  assert.equal(ids.size, 0);
}
verifyReplays(tests, games, matches, "official");
// The historical and current events share matches. Use the live catalogue
// rules and the verified field to decide which records count toward Elo.
const current = JSON.parse(readFileSync("public/arena384/field.json", "utf8"));
const arena = "public/arena384";
const batches = read("index", arena);
const pilots = read("pilots", arena);
const ladders = read("calibrations", arena);
const referenceGames = read("reference", arena);
const supplement = JSON.parse(readFileSync("supplement/index.json", "utf8"));
const catalogue = arenaCatalogue(tests, supplement.tests, batches, [...pilots, ...ladders, ...referenceGames], current.matches);
assert(current.dashboardComplete && current.poolComplete);
assert.equal(current.rows.length, 27);
const topFish = current.rows.find(row => row.name === "Super JEPAfish");
// Check both size claims separately, including classical entries with zero learned parameters.
for (const [metric, cutoff, count] of [["mb", 2, 12], ["parameters", 300000, 11]]) {
  const eligible = current.rows.filter(r => Number.isFinite(r[metric]) && r[metric] < cutoff);
  assert.equal(eligible.length, count, "Recheck the published size comparison for " + metric);
  assert(eligible.includes(topFish) && eligible.every(r => r.rank >= topFish.rank));
}
const benchmarkMatch = current.matches.find(m => m.id === 632);
assert.deepEqual([benchmarkMatch.dev, benchmarkMatch.base, benchmarkMatch.w, benchmarkMatch.d,
  benchmarkMatch.l, benchmarkMatch.scorePct], [topFish.name, "Classic Benchmark NNUE", 38, 37, 25, 56.5]);
const homepage = JSON.parse(readFileSync("arena-summary.json", "utf8"));
assert.equal(topFish.engineBytes, 1460736, "Check the uncompressed v0.1.0 engine file size");
assert.equal(topFish.mb, Number((topFish.engineBytes / 1e6).toFixed(5)));
assert.deepEqual(homepage.speed, {elo: topFish.elo, rank: topFish.rank, games: current.counts.games,
  players: current.rows.length, stockfish2400: true, engineBytes: topFish.engineBytes,
  ratings: Object.fromEntries(current.rows.map(r=>[r.name,r.elo]))});
assert.equal(catalogue.tests.length, pairs(current.rows.length));
assert.equal(current.matches.length, catalogue.tests.length);
const currentIds = new Set(current.matches.map(m => m.id));
assert.equal(currentIds.size, 351);
assert.deepEqual(new Set(catalogue.tests.map(t => t.id)), currentIds);
for (const match of current.matches) {
  const t = catalogue.entries.get(match.id).test;
  assert(match.verified && !t.pending && match.games === 100);
  assert.deepEqual([t.wins, t.draws, t.losses], [match.w, match.d, match.l]);
}
for (const {test:t, games:rows} of [...batches, ...pilots, ...ladders, ...referenceGames]) {
  verifyReplays([t], rows, [{ id:t.id, dev:t.dev, name:t.base, games:t.games,
    verified:true, w:t.wins, d:t.draws, l:t.losses }], arena);
}
assert.equal(current.counts.games, 35100);
const limited = "Stockfish 19 (2400)";
const limitedTests = current.matches.filter(m => [m.dev, m.base].includes(limited));
assert.equal(limitedTests.length, 26);
assert(limitedTests.some(m => m.id === 840 && m.dev === "Super JEPAfish"));
assert.deepEqual(new Set(limitedTests.map(m => m.id)), new Set(referenceGames.map(({test}) => test.id)));
assert(current.rows.every(r => r.games === 2600 && r.acplComplete && r.name !== "Stockfish 16"));
const primary = JSON.parse(readFileSync(arena + "/long-field.json", "utf8"));
const longBatches = read("long", arena);
const rawName = name => ({"Super JEPAfish": "JEPAfish", "Classic Benchmark NNUE": "NNUE Benchmark"})[name] || name;
const longFish = primary.rows.find(r => r.name === topFish.name);
const {speed, ...summary} = homepage;
assert.deepEqual(summary, {elo: longFish.elo, rank: longFish.rank, games: 7800, players: 13,
  stockfish2400: true, engineBytes: topFish.engineBytes,
  ratings: Object.fromEntries(primary.rows.map(r=>[r.name,r.elo]))});
assert.equal(primary.calibration.source, "CCI E1 LTC");
assert.equal(current.calibration.source, "CCI E1 STC");
assert.equal(primary.tc, "60+0.6");
assert.equal(primary.flagToleranceMs, 250);
assert.equal(primary.rows.length, 13);
assert(primary.rows.every(r => r.games === 1200 && r.flags === 0 && r.acpl == null));
assert.deepEqual([longFish.elo, longFish.rank, longFish.w, longFish.d, longFish.l], [2664,8,358,112,730]);
assert.equal(longBatches.length, 78);
assert.equal(primary.matches.length, 78);
assert.equal(new Set(primary.matches.map(m=>[m.dev,m.base].sort().join("|"))).size,78);
assert.deepEqual(new Set(longBatches.map(item => item.test.id)), new Set(primary.matches.map(m=>m.id)));
for (const {test:t,games:rows} of longBatches) {
  const m = primary.matches.find(m=>m.id===t.id);
  assert(!currentIds.has(m.id) && t.tc==="60+0.6" && m.verified && m.games===100);
  assert.deepEqual([t.wins,t.draws,t.losses], [m.w,m.d,m.l]);
  verifyReplays([t],rows,[{...m,dev:rawName(m.dev),name:rawName(m.base)}],arena);
}
const newHighlights=JSON.parse(readFileSync("best-games-long.json","utf8"));
assert.equal(newHighlights[0].test,880);
for (const game of newHighlights) {
  const m=primary.matches.find(m=>m.id===game.test);
  assert.deepEqual(game.record,[m.w,m.d,m.l]);
  const raw=read(game.test+"-"+Math.floor((game.game-1)/10),arena)[(game.game-1)%10];
  assert(raw.gameNumber===game.game && raw.testId===game.test);
  assert(raw.pgn.includes('['+game.color+' "JEPAfish"]'));
  assert(raw.pgn.includes('[Result "'+(game.color==="White"?"1-0":"0-1")+'"]'));
}
assert.equal(ladders.reduce((n, item) => n + item.games.length, 0), 1200);
assert(ladders.every(item => !currentIds.has(item.test.id)));
const curve = JSON.parse(readFileSync("public/study-data/flagship-mae.json","utf8"));
assert.equal(curve.complete, true);
assert.deepEqual(curve.points.map(p => p.games), Array.from({length:20}, (_, i) => (i + 1) * 50000));
const reportHtml = readFileSync("public/JEPAfish-Study.html", "utf8");
for (const label of ["JEPAfish v0.1.0", "December 21, 2026", "7,800", "35,100", "2,664", "2,944", "CCI", "250 ms", "2,400 setting", "MAE · centipawns",
                     "950,000", "120.44", "120.51", "145.50", "?games=876", "?games=877"]) {
  assert(reportHtml.includes(label), "Missing current report metric " + label);
}
assert(!reportHtml.includes("Stockfish 16"));
for (const file of ["Championship.xlsx", "JEPAfish-Study.pdf", "JEPAfish-Study.docx",
                    "JEPAfish-source.zip", "JEPAfish-Engine-Source.zip", "JEPAfish-OpenBench-PGN.zip",
                    "JEPAfish-60s-PGN.zip", "study-data/long-field.csv", "study-data/speed-field.csv",
                    "study-data/long-opponents.csv", "study-data/speed-opponents.csv"]) {
  assert(existsSync("public/" + file), "Missing public artifact " + file);
}
const library = JSON.parse(readFileSync("best-games.json","utf8"));
assert.equal(library.length, 8);
for (const game of library) {
  assert(currentIds.has(game.test));
  const record = current.matches.find(m => m.id === game.test);
  assert.deepEqual(game.record, record.dev === "Super JEPAfish"
    ? [record.w, record.d, record.l] : [record.l, record.d, record.w]);
  assert(reportHtml.includes(`?test=${game.test}&amp;game=${game.game}&amp;ply=${game.ply}`));
}
const flagship = curve.points.find(row => row.games === 1000000);
for (const [path, hash] of [
  ["engine/JEPAfish-384.nnue",flagship.sha256],
  ["engine/JEPAfish-live.pred",flagship.predictorSha256],
  ["JEPAfish-Windows-x64.zip",readFileSync("public/JEPAfish-Windows-x64.sha256","utf8").split(/\s+/)[0]],
]) {
  assert.equal(createHash("sha256").update(readFileSync("public/" + path)).digest("hex"),hash,path);
}
console.log("Verified 7,800 Main Arena games, 35,100 Speed Chess games, 1,200 independent ladder games, replays and release weights.");
if (existsSync("calibration/index.json")) {
  const t = JSON.parse(readFileSync("calibration/index.json", "utf8"));
  assets.add("calibration/index.json");
  const match = data.calibrations.find((m) => m.id === t.id);
  assert(
    match?.verified &&
      match.dev === "JEPAfish" &&
      match.name === "Stockfish 19 (2800)",
  );
  assert(!ids.has(t.id) && t.id !== 82 && t.games === 100);
  assert.deepEqual([t.wins, t.draws, t.losses], [match.w, match.d, match.l]);
  const listings = read("games", "calibration");
  assert.equal(listings.length, t.games);
  verifyReplays([t], listings, [match], "calibration");
  const feature = read(
    t.id + "-" + Math.floor((t.gameNumber - 1) / 10),
    "calibration",
  ).find((g) => g.gameNumber === t.gameNumber);
  const game = parse(feature.pgn);
  const side = (t.gameNumber - 1) % 2;
  assert.equal(game.names[side], "JEPAfish");
  assert.equal(game.result, side ? "0-1" : "1-0");
  const forecast = read("forecast", "calibration");
  assert(t.plies.includes(t.ply));
  for (const ply of t.plies) {
    const report = feature.changes[ply].find(([i]) => i === side)[1];
    assert.equal(report.ply, ply);
    for (const chosen of [false, true]) {
      const illustration = forecast[ply + (chosen ? "/chosen" : "")];
      assert.equal(illustration.model, "JEPAfish-v1.nnue");
      assert.equal(
        projectedLine(game.positions[ply], report, illustration, chosen).length,
        report.horizon + 1 + Number(chosen),
      );
    }
  }
  console.log(
    "Separately verified 100 calibration games and both featured forecast views.",
  );
}
if (
  existsSync("bench/lewm/result.json") ||
  existsSync("supplement/index.json")
) {
  // This archive is independently indexed. None of its games enter the
  // championship's rating fit, standings, official filters or downloads.
  const study = JSON.parse(readFileSync("bench/lewm/result.json", "utf8"));
  const { tests: extra } = JSON.parse(
    readFileSync("supplement/index.json", "utf8"),
  );
  assets.add("supplement/index.json");
  const records = read("games", "supplement");
  assert.equal(extra.length, 2);
  assert.equal(records.length, 200);
  assert.deepEqual(
    new Set(extra.map((t) => t.dev)),
    new Set(["JEPAfish (supplement)", "Benchmark NNUE (supplement)"]),
  );
  for (const t of extra) {
    assert(
      !ids.has(t.id) &&
        t.id !== 82 &&
        t.games === 100 &&
        t.base === "LeWM-Chess",
    );
    const result = study.matches.find((m) => m.id === t.id);
    assert(
      result &&
        !result.error &&
        result.audit.startsWith("#" + t.id + " verified 100 legal games,"),
    );
    for (const [k, v] of Object.entries(t)) assert.equal(v, result[k]);
  }
  verifyReplays(
    extra,
    records,
    study.matches.map((m) => ({
      ...m,
      name: m.base,
      w: m.wins,
      d: m.draws,
      l: m.losses,
      verified: true,
    })),
    "supplement",
  );
  console.log(
    "Separately verified 200 supplemental LeWM-Chess replays against the audited PGNs.",
  );
}
console.log(
  "Verified " +
    tests.length +
    " matches, " +
    games.length.toLocaleString("en-US") +
    " replay IDs, both sets of deployment weights and the archived Stockfish win.",
);
process.env.VITE_OFFICIAL = "1";
const bundle = await build({ base: "./", build: {
  copyPublicDir: false,
  rolldownOptions: {input: ["index.html", "community-static.jsx"]},
} });
const omitted = new Set(["public/dozen.nnue", "public/dozen.nnue.pred", "public/arena384/standings.json",
  "public/arena384/legacy.json", "public/arena384/profiles.json"]);
cpSync("public","dist",{recursive:true,filter:path=>!omitted.has(path.replaceAll("\\","/"))});
for (const file of assets) cpSync(file, "dist/" + file);
cpSync("LICENSE", "dist/LICENSE");
cpSync("community-config.js","dist/community-config.js");
// The portable paper stays script-free. Add only the signup entry to hosted
// navigation, never the app's visit counter or game code.
assert.doesNotMatch(reportHtml, /community-config\.js|community-api\.js|<script\b/i);
const chunks = [bundle].flat().flatMap(part=>part.output).filter(item=>item.type==="chunk");
const signup = chunks.find(chunk=>chunk.isEntry && chunk.name==="community-static");
assert(signup, "Missing signup entry");
const styles = new Set();
const signupChunks = new Set();
function collectSignup(chunk) {
  if (signupChunks.has(chunk.fileName)) return;
  signupChunks.add(chunk.fileName);
  assert(!chunk.moduleIds.some(id=>/community-visit\.js$|main\.jsx$/.test(id)), "Unexpected app code on static page");
  for (const css of chunk.viteMetadata.importedCss) styles.add(css);
  for (const name of chunk.imports) collectSignup(chunks.find(other=>other.fileName===name));
}
collectSignup(signup);
assert(styles.size, "Missing signup styles");
for (const [file, prefix] of [
  ["JEPAfish-Study.html","./"], ["opponents/stockfish/index.html","../../"], ["opponents/smallbrain/index.html","../../"],
]) {
  const page = readFileSync("dist/"+file,"utf8");
  const anchor = `<link rel="stylesheet" href="${prefix}site-nav.css">`;
  assert(page.includes(anchor));
  const tags = [...styles].map(css=>`<link rel="stylesheet" href="${prefix}${css}">`);
  tags.push(`<script type="module" src="${prefix}${signup.fileName}"></script>`);
  // Keep the link available before the dialog loads, including on slow phones.
  const reportLink = '<a class="dashboard-report"';
  assert(page.includes(reportLink));
  const community = `<span class="community-slot"><a class="home-community-link" href="${prefix}#community">Join the Community</a></span>`;
  writeFileSync("dist/"+file, page.replace(anchor,[anchor,...tags].join("\n"))
    .replace(reportLink, community + "\n  " + reportLink));
}
// Maintain historical Pages URLs with the current public artifacts. The root
// files on the source branch are inputs to verification of the first event.
for (const [alias, active] of Object.entries({
  "championship.json": "arena384/long-field.json",
  "Championship.html": "JEPAfish-Study.html",
  "JEPAfish.pdf": "JEPAfish-Study.pdf",
  "Championship-Games.zip": "JEPAfish-60s-PGN.zip",
  "JEPAfish-v1.zip": "JEPAfish-Windows-x64.zip",
})) cpSync("dist/" + active, "dist/" + alias);
const components = [
  "react",
  "react-dom",
  "react-chessboard",
  "chess.js",
  "@fontsource-variable/inter",
  "lucide-react",
  "scheduler",
  "@dnd-kit/core",
  "@dnd-kit/accessibility",
  "@dnd-kit/utilities",
  "tslib",
];
const notices = components.map(
  (name) =>
    name +
    "\n\n" +
    readFileSync(
      "node_modules/" + name + "/LICENSE" + (name === "tslib" ? ".txt" : ""),
      "utf8",
    ),
);
writeFileSync("dist/NOTICES.txt", notices.join("\n\n"));
writeFileSync("dist/.nojekyll", "");

// Include archive aliases and on-demand downloads in the published size.
const publishedFiles = readdirSync("dist",{recursive:true,withFileTypes:true}).filter(item=>item.isFile());
const publishedBytes = publishedFiles.reduce((sum,item)=>sum+statSync(item.parentPath+"/"+item.name).size,0);
assert(publishedBytes < 1_000_000_000, "Published site exceeds GitHub Pages' 1 GB limit");
console.log("Published site:",publishedFiles.length,"files,",publishedBytes,"bytes including optional downloads.");
