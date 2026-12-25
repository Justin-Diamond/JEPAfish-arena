import { arenaPages } from "./arena-pages.js";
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

function verifyReplays(tests, games, matches, root, checkReplay) {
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
      for (const replay of chunk) {
        const { testId, gameNumber, pgn, changes } = replay;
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
        checkReplay?.(replay, game);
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
const clockPairs = JSON.parse(readFileSync("public/study-data/clock-pairs.json", "utf8"));
const aliases = JSON.parse(readFileSync("bench/recorded-names.json", "utf8"));
// Original long-clock PGNs kept the four-label checkpoint under its original name.
const rawName = name => name === "Classic Benchmark NNUE" ? "NNUE Benchmark" : aliases[name] ?? name;
const eventIds = new Map(clockPairs.long.map(m => [m.id, m]));
const primaryMatches = new Map(primary.matches.map(m => [m.id, m]));

// The paper's 13-player event is an immutable subset of the extended event.
// Pin the ordered player IDs and all 7,800 results in opening-book order,
// independently of the rescaled Elo estimates and the order of new matches.
const originalPlayers = new Set();
const originalScores = Array.from({length: pairs(13)}, (_, i) => {
  const m = eventIds.get(875 + i);
  assert(m, "Missing original long-clock match " + (875 + i));
  originalPlayers.add(m.dev).add(m.base);
  return [m.id, m.dev, m.base, clockPairs.scores[m.id]];
});
assert.equal(originalPlayers.size, 13);
assert.equal(createHash("sha256").update(JSON.stringify(originalScores)).digest("hex"),
  "611480586574d4e17697c3844be33aba8644413afde8fc14a07f1f6c4209fc11",
  "The 13-player study results must not be replaced when expanding the field");

// Only the complete original field or the entire speed roster can be published.
const expanded = primary.rows.length === current.rows.length;
const expectedPlayers = expanded ? new Set(current.rows.map(r => r.name)) : originalPlayers;
const playerCount = expectedPlayers.size;
const pairCount = pairs(playerCount);
const perMatch = clockPairs.openings.length * 2;
const longGames = pairCount * perMatch;
assert.equal(perMatch, 100);
assert.deepEqual(clockPairs.openings, [...new Set(clockPairs.openings)].sort());
assert.equal(new Set([...expectedPlayers].map(rawName)).size, playerCount);
assert.equal(primary.rows.length, playerCount);
assert.deepEqual(new Set(primary.rows.map(r => r.name)), expectedPlayers);
assert(primary.final && primary.poolComplete && primary.dashboardComplete && !primary.provisional);
assert.equal(primary.event, "long");
assert.equal(clockPairs.long.length, pairCount);
assert.equal(eventIds.size, pairCount);
assert.equal(primary.matches.length, pairCount);
assert.equal(primaryMatches.size, pairCount);
assert.equal(longBatches.length, pairCount);
assert.deepEqual(new Set(longBatches.map(item => item.test.id)), new Set(eventIds.keys()));
assert.deepEqual(new Set(primaryMatches.keys()), new Set(eventIds.keys()));
assert.deepEqual(new Set(Object.keys(clockPairs.scores)),
  new Set([...currentIds, ...eventIds.keys()].map(String)));
assert.equal(primary.counts.games, longGames);
assert.equal(primary.counts.expectedGames, longGames);
assert.equal(primary.counts.pairings, pairCount);
assert.equal(primary.counts.expectedPairings, pairCount);
assert.equal(primary.counts.gamesPerPlayerAtCompletion, (playerCount - 1) * perMatch);
const longFish = primary.rows.find(r => r.name === topFish.name);
const {speed, rated, ratedSpeed, matchIds, flags, ...summary} = homepage;
const comparison = JSON.parse(readFileSync(arena + "/rated-field.json","utf8"));
const speedSubset = JSON.parse(readFileSync(arena + "/rated-speed-field.json","utf8"));
assert.deepEqual([speedSubset.rows.length,speedSubset.matches.length,speedSubset.variants.length,speedSubset.variantMatches.length],[19,171,8,138]);
assert.deepEqual([ratedSpeed.elo,ratedSpeed.rank,ratedSpeed.games],[2558,9,17100]);
assert.equal(speedSubset.calibration.proxy,true);
assert.equal(speedSubset.calibration.provisional,true);
assert.deepEqual(speedSubset.calibration.anchors.map(r=>r.name),["Stockfish 19 (2400)"]);
assert.equal(ratedSpeed.ratings["Stockfish 19 (2400)"],2400);
assert.equal(ratedSpeed.ratings["Classic Benchmark NNUE"],2478);
assert.deepEqual(ratedSpeed.ratings,Object.fromEntries(speedSubset.rows.map(r=>[r.name,r.elo])));
assert.deepEqual(matchIds, primary.matches.map(m=>m.id).sort((a,b)=>a-b));
assert.equal(flags,primary.flags);
const keep = new Set(primary.rows.filter(r=>r.group==="External" || ["LeWM-Chess","Super JEPAfish","Classic Benchmark NNUE"].includes(r.name)).map(r=>r.name));
assert.equal(keep.size,19);
assert.deepEqual(comparison.matches,primary.matches.filter(m=>keep.has(m.dev)&&keep.has(m.base)));
assert.deepEqual([rated.games,rated.rank,rated.elo,comparison.matches.length],[17100,11,2709,171]);
assert.deepEqual(comparison.rows.map(r=>r.name).sort(),[...keep].sort());
assert.deepEqual(rated.ratings,Object.fromEntries(comparison.rows.map(r=>[r.name,r.elo])));
for(const r of comparison.rows){
  const games = comparison.matches.filter(m=>[m.dev,m.base].includes(r.name));
  assert.equal(games.length,18);
  for(const k of "wdl") assert.equal(r[k],games.reduce((s,m)=>s+m[m.dev===r.name?k:({w:"l",d:"d",l:"w"})[k]],0));
}
// Verify the active comparison independently of the archived paper snapshot.
const activeSummary = JSON.parse(readFileSync("fixed-summary.json","utf8"));
const fresh = read("fixed-index",arena);
assert.equal(fresh.length,19);
for (const {test,games} of fresh) {
  const batch = read(test.id,arena);
  assert.equal(batch.length,100);
  assert.equal(games.length,100);
  assert.equal(activeSummary.matchIds.includes(test.id),test.tc==="60+0.6");
  batch.forEach(({testId,gameNumber,pgn},i)=>{
    assert.equal(testId,test.id);
    assert.equal(gameNumber,i+1);
    assert.ok(pgn.includes('[Result "' + games[i].result + '"]'));
  });
}
for(const [name,snapshot,previous] of [["fixed",activeSummary.rated,comparison],["fixed-speed",activeSummary.ratedSpeed,speedSubset]]){
  const field=JSON.parse(readFileSync(arena+"/"+name+"-field.json","utf8"));
  const members=new Set(field.rows.map(r=>r.name));
  assert.equal(members.size,19);
  assert.ok(!members.has("Classic Benchmark NNUE"));
  assert.equal(field.rows.find(r=>r.name==="Super Benchmark NNUE").parameters,148033);
  assert.deepEqual(snapshot.ratings,Object.fromEntries(field.rows.map(r=>[r.name,r.elo])));
  assert.deepEqual(field.variants,previous.variants);
  assert.equal(field.matches.length,171);
  for (const row of field.rows) {
    const legs=field.matches.filter(m=>[m.dev,m.base].includes(row.name));
    assert.equal(legs.length,18);
    assert.equal(new Set(legs.flatMap(m=>[m.dev,m.base])).size,19);
    for(const k of "wdl") assert.equal(row[k],legs.reduce((s,m)=>s+m[m.dev===row.name?k:({w:"l",d:"d",l:"w"})[k]],0));
  }
}

const retry = JSON.parse(readFileSync("public/study-data/retry-1000.json","utf8"));
assert.equal(retry.games,1000);
assert.equal((100*(1-(retry.totals.dev.retries/retry.totals.dev.moves)/(retry.totals.base.retries/retry.totals.base.moves))).toFixed(1),"13.3");
assert.deepEqual(summary, {elo: longFish.elo, rank: longFish.rank, games: longGames, players: playerCount,
  stockfish2400: true, engineBytes: topFish.engineBytes,
  ratings: Object.fromEntries(primary.rows.map(r=>[r.name,r.elo]))});
assert.equal(primary.calibration.source, "CCI E1 LTC");
assert.equal(current.calibration.source, "CCI E1 STC");
assert.equal(primary.tc, "60+0.6");
assert.equal(primary.flagToleranceMs, 250);
if (!expanded)
  assert.deepEqual([longFish.elo, longFish.rank, longFish.w, longFish.d, longFish.l], [2664,8,358,112,730]);
const longPairs = new Set();
const records = new Map([...expectedPlayers].map(name => [name, { w:0, d:0, l:0, flags:0 }]));
const openingIndex = new Map(clockPairs.openings.map((name, i) => [name, i]));
for (const {test:t,games:rows} of longBatches) {
  const m = primaryMatches.get(t.id);
  const source = eventIds.get(t.id);
  assert(Number.isSafeInteger(t.id) && t.id > 0 && !catalogue.entries.has(t.id) && !currentIds.has(t.id));
  assert(m.verified && t.finished && m.games === perMatch && rows.length === perMatch);
  assert(t.tc === primary.tc && t.btc === primary.tc && m.tc === primary.tc);
  assert(expectedPlayers.has(m.dev) && expectedPlayers.has(m.base) && m.dev !== m.base);
  longPairs.add(JSON.stringify([m.dev, m.base].sort()));
  assert.deepEqual([m.dev,m.base,m.w,m.d,m.l], [source.dev,source.base,source.w,source.d,source.l]);
  assert.deepEqual([t.wins,t.draws,t.losses], [m.w,m.d,m.l]);
  const flags = {dev:0, base:0};
  const scores = Array(perMatch);
  verifyReplays([t], rows, [{...m,dev:rawName(m.dev),name:rawName(m.base)}], arena, (replay, game) => {
    const { pgn, gameNumber, changes, flag } = replay;
    assert.equal(game.testId, t.id);
    assert.equal(game.gameNumber, gameNumber);
    assert(openingIndex.has(game.opening) && pgn.includes('[Opening "' + game.opening + '"]'));
    assert(pgn.includes('[TimeControl "' + primary.tc + '"]') && pgn.includes('[SearchLimit "' + primary.tc + '"]'));
    const devColor = (gameNumber - 1) % 2;
    const white = {"1-0":2, "1/2-1/2":1, "0-1":0}[game.result];
    assert(Number.isInteger(white));
    const idx = 2 * openingIndex.get(game.opening) + devColor;
    assert.equal(scores[idx], undefined, "Repeated opening/color in match " + t.id);
    scores[idx] = devColor ? 2 - white : white;
    assert.equal(Boolean(flag), pgn.includes('[Termination "time forfeit"]'));
    if (flag) {
      const color = (changes.length - 1) % 2;
      const side = color === devColor ? "dev" : "base";
      assert.equal(flag.side, side);
      assert.notEqual(white, color ? 0 : 2, "Flagged player cannot win");
      const previous = changes[changes.length - 3]?.find(([i]) => i === color);
      const remaining = previous ? previous[1].clockNs : 60_000_000_000;
      assert(Number.isSafeInteger(flag.wallNs) && Number.isSafeInteger(flag.overNs));
      assert.equal(flag.wallNs - remaining, flag.overNs);
      assert(flag.overNs >= primary.flagToleranceMs * 1e6);
      flags[side]++;
    }
  });
  assert.equal(scores.join(""), clockPairs.scores[t.id], "Wrong opening results in match " + t.id);
  for (const side of ["dev","base"]) {
    assert.equal(flags[side], source[side + "_stats"].flags);
    assert.equal(flags[side], m[side + "Stats"].flags);
    if (t.id >= 875 && t.id <= 952) assert.equal(flags[side], 0);
    const row = records.get(m[side]);
    row.w += side === "dev" ? m.w : m.l;
    row.l += side === "dev" ? m.l : m.w;
    row.d += m.d;
    row.flags += flags[side];
  }
}
assert.equal(longPairs.size, pairCount);
let longFlags = 0;
for (const [i, row] of primary.rows.entries()) {
  const {w, d, l, flags} = row;
  assert.deepEqual({w, d, l, flags}, records.get(row.name));
  assert.equal(row.games, w + d + l);
  assert.equal(row.games, primary.counts.gamesPerPlayerAtCompletion);
  assert.equal(row.rank, i + 1);
  assert(Number.isFinite(row.estimate) && (!i || row.estimate <= primary.rows[i-1].estimate));
  assert(row.acpl == null);
  longFlags += flags;
}
assert.equal(primary.flags, longFlags);
assert.equal(primary.counts.flags, longFlags);
const newHighlights=JSON.parse(readFileSync("best-games-long.json","utf8"));
function checkHighlights(games,clock) {
  const field=JSON.parse(readFileSync(arena+"/"+clock+"-field.json","utf8"));
  const fish="JEPAfish 384 (1M)";
  const top=field.rows.filter(r=>field.matches.some(m=>
    m.dev===fish && m.base===r.name && m.w>0 || m.base===fish && m.dev===r.name && m.l>0
  )).slice(0,8);
  assert.equal(games.length,8);
  for(const [i,g] of games.entries()){
    const m=field.matches.find(m=>m.id===g.test);
    const dev=m.dev===fish;
    assert.equal(dev?m.base:m.dev,top[i].name);
    assert.equal(g.elo,top[i].elo);
    assert.deepEqual(g.record,dev?[m.w,m.d,m.l]:[m.l,m.d,m.w]);
    const raw=read(g.test+"-"+Math.floor((g.game-1)/10),arena)[(g.game-1)%10];
    assert.equal(raw.testId,g.test);
    assert.equal(raw.gameNumber,g.game);
    assert(raw.pgn.includes('['+g.color+' "'+(clock==="family"?"Tiny JEPAfish":fish)+'"]'));
    assert(raw.pgn.includes('[Result "'+(g.color==="White"?"1-0":"0-1")+'"]'));
    assert(g.line.endsWith("#"));
  }
}
checkHighlights(newHighlights,"family");
assert.equal(ladders.reduce((n, item) => n + item.games.length, 0), 1200);
assert(ladders.every(item => !currentIds.has(item.test.id)));
const curve = JSON.parse(readFileSync("public/study-data/flagship-mae.json","utf8"));
assert.equal(curve.complete, true);
assert.deepEqual(curve.points.map(p => p.games), Array.from({length:20}, (_, i) => (i + 1) * 50000));
const reportHtml = readFileSync("public/JEPAfish-Study.html", "utf8");
// Compare each release to the matching supervised evaluator.
for(const label of ["December 24, 2026","13.3%","17,100","2,687","2,709","2,403","2,383","JEPAguppy","CCI","148,033","9,253","120.51","120.23","168.77","172.10","287.48","291.02","?games=1135"]){
  assert(reportHtml.includes(label),"Missing family evidence "+label);
}
for(const clock of ["family","family-speed"]){
  const field=JSON.parse(readFileSync(arena+"/"+clock+"-field.json","utf8"));
  assert.equal(field.matches.length,171);
  assert.equal(field.rows.length,19);
  for(const row of field.rows){
    const legs=field.matches.filter(m=>[m.dev,m.base].includes(row.name));
    assert.equal(legs.length,18);
    assert.equal(row.games,1800);
    for(const k of "wdl")assert.equal(row[k],legs.reduce((s,m)=>s+m[m.dev===row.name?k:({w:"l",d:"d",l:"w"})[k]],0));
  }
}
assert(!reportHtml.includes("Stockfish 16"));
for (const file of ["Championship.xlsx", "JEPAfish-Study.pdf", "JEPAfish-Study.docx",
                    "JEPAfish-source.zip", "JEPAfish-Engine-Source.zip", "JEPAfish-OpenBench-PGN.zip",
                    "JEPAfish-60s-PGN.zip", "study-data/long-field.csv", "study-data/speed-field.csv",
                    "study-data/long-opponents.csv", "study-data/speed-opponents.csv"]) {
  assert(existsSync("public/" + file), "Missing public artifact " + file);
}
const library = JSON.parse(readFileSync("best-games.json","utf8"));
checkHighlights(library,"family-speed");
assert(!reportHtml.includes("speed-games"));
for (const game of library) assert(!reportHtml.includes(`?test=${game.test}&amp;`));
for (const game of JSON.parse(readFileSync("small-wins.json","utf8"))) {
  const [name,index]=game.test.split("-");
  const event=(name==="minnow"?90000:96000)+Number(index);
  const games=gunzipSync(readFileSync("public/"+name+"/games.pgn.gz")).toString()
    .split(/\n+(?=\[Event )/).filter(p=>p.startsWith(`[Event "OpenBench ${event}"]`));
  assert.equal(games.length,100);
  const pgn=games[game.game-1];
  assert(pgn.includes('[TimeControl "60+0.6"]'));
  assert(pgn.includes(`[${game.color} "${game.engine}"]`));
  assert(pgn.includes(`[Result "${game.color==="White"?"1-0":"0-1"}"]`));
  assert(reportHtml.includes(`?games=best&amp;highlight=${game.test}&amp;game=${game.game}`));
}
for (const game of newHighlights.slice(0,5)) {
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
console.log("Verified", longGames.toLocaleString("en-US"), "Main Arena games with", longFlags,
  "time forfeits, 35,100 archived Speed Chess games, 1,200 independent ladder games, replays and release weights.");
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
const omitted = new Set(["public/minnow/JEPAminnow-Draft.pdf","public/engine/JEPAfish-live.wasm","public/dozen.nnue", "public/dozen.nnue.pred", "public/arena384/standings.json",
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
  const tabs = arenaPages.map(([name, href]) =>
    `    <a href="${prefix}${href.slice(2)}">${name}</a>`).join("\n");
  const nav = /<nav class="arena-tabs" aria-label="Main">[\s\S]*?<\/nav>/;
  assert.match(page, nav);
  writeFileSync("dist/"+file, page.replace(nav, `<nav class="arena-tabs" aria-label="Main">\n${tabs}\n  </nav>`)
    .replace(anchor,[anchor,...tags].join("\n"))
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
