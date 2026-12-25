import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { archivePage, archivePlayers, arenaEvent, arenaRoutes, entrantKey, entrantKeys, forfeitLabel, matchEvent, playerKey } from "./games.js";
import { profileKey } from "./engine-profiles.js";
import { arenaCatalogue, gameListing, gameNames } from "./replay-archive.js";

const match = (id, dev, base) => ({ id, dev, base, games: 2 });
const classic = "Classic JEPAfish";
const benchmark = "Classic Benchmark NNUE";
const current = "JEPAfish 384 (1M)";
const currentBenchmark = "Benchmark NNUE 384 (1M)";
const modern = "Super JEPAfish";
const lewm = "LeWM-Chess";
const original = [match(264, "JEPAfish", "Benchmark NNUE")];
const legacy = [
  match(307, "JEPAfish (supplement)", lewm),
  match(308, "Benchmark NNUE (supplement)", lewm),
];
const pilots = [
  match(552, modern, "JEPAfish"),
  match(571, modern, "JEPAfish"),
  match(629, modern, currentBenchmark),
  match(632, modern, "Benchmark NNUE"),
].map((t) => ({ test: { ...t, scope: "pilot" } }));
const matches = [
  match(264, classic, benchmark),
  match(307, classic, lewm),
  match(308, benchmark, lewm),
  match(552, modern, current),
  match(629, modern, currentBenchmark),
  match(632, modern, benchmark),
];

test("The two public tournaments remain separate even where the PGN tags differ from the entrant IDs", () => {
  const read = name => readFileSync(new URL("./public/arena384/"+name,import.meta.url));
  const long = JSON.parse(read("long-field.json"));
  const speed = JSON.parse(read("field.json"));
  const batches = JSON.parse(gunzipSync(read("long.bin")));
  const { entries, tests } = arenaCatalogue([], [], batches, [], long.matches);
  const size = long.rows.length;
  const pairings = size * (size - 1) / 2;
  assert.ok(size === 13 || size === 27);
  assert.equal(tests.length, pairings);
  assert.equal(archivePlayers(tests).size, size);
  assert.equal(forfeitLabel(), forfeitLabel(long.flags));
  for (const { name } of [...long.rows, ...speed.rows]) {
    assert.ok(entrantKeys.includes(playerKey(name)), name);
    assert.equal(entrantKey(profileKey(name), profileKey), playerKey(name), name);
  }
  assert(speed.matches.every(m => !entries.has(m.id) && matchEvent(m.id) === "speed"));
  assert(tests.every(t => !t.pending && t.tc === "60+0.6" && matchEvent(t.id) === "long"));
  const games = gameListing(entries, batches.flatMap(b => b.games));
  assert.equal(games.length, 100 * pairings);
  const page = (key, outcome) => archivePage({tests, games},key,0,outcome);
  assert.equal(page("super-jepafish").total, 100 * (size - 1));
  assert.equal(page("classic-benchmark-nnue").total, 100 * (size - 1));
  assert.equal(page("877","super-jepafish-w").total, 29);
  assert.equal(page("877","classic-benchmark-nnue-w").total, 27);
  assert.equal(page("877","d").total, 44);
  assert.deepEqual(page("877").rows[0].names,[modern,benchmark]);
  assert.equal(arenaEvent(new URLSearchParams("?leaderboard=1&profile=jepafish"),profileKey), "long");
  assert.equal(arenaEvent(new URLSearchParams("?leaderboard=1&profile=nnue-benchmark"),profileKey), "long");
});

test("Public profile slugs resolve to their original checkpoint keys as the roster expands", () => {
  const main = {"Super JEPAfish": 2600};
  const speed = {ratings: {...main, "JEPAfish 384 (1M)": 2400, "Blind Benchmark NNUE": 2350}};
  const before = arenaRoutes({ratings:main, speed});
  const after = arenaRoutes({ratings:speed.ratings, speed});
  for (const key of ["jepafish", "latent-nnue"]) {
    const query = new URLSearchParams("?games=" + key);
    assert.equal(before.arenaEvent(query, profileKey), "speed");
    assert.equal(after.arenaEvent(query, profileKey), "long");
  }
  assert.equal(after.entrantKey("jepafish", profileKey), "jepafish-384-1m");
  assert.equal(after.entrantKey("latent-nnue", profileKey), "blind-benchmark-nnue");
});

test("the verified field admits pilots once and keeps unranked controls accessible only by ID", () => {
  const { entries, tests } = arenaCatalogue(
    original,
    legacy,
    [pilots[0]],
    pilots,
    matches,
  );
  assert.deepEqual(
    tests.map((t) => t.id),
    [632, 629, 552, 308, 307, 264],
  );
  assert.equal(entries.get(571).rated, false);
  assert.equal(entries.get(571).test.base, current);
  assert.equal(entries.get(307).source, "supplement");
  assert.equal(entries.get(552).source, "arena384");
  assert.equal(entries.get(632).test.scope, "tournament");
  assert.equal(archivePlayers(tests).size, 6);
});

test("PGN colors, explorer names and result filters agree for both generations", () => {
  const { entries, tests } = arenaCatalogue(
    original,
    legacy,
    [],
    pilots,
    matches,
  );
  const raw = [...original, ...legacy, ...pilots.map((x) => x.test)];
  const games = [];
  for (const { id, dev, base } of matches) {
    const t = raw.find((x) => x.id === id);
    for (const reversed of [false, true]) {
      const names = reversed ? [t.base, t.dev] : [t.dev, t.base];
      const pgn =
        '[White "' + names[0] + '"]\r\n[Black "' + names[1] + '"]\r\n';
      const expected = reversed ? [base, dev] : [dev, base];
      assert.deepEqual(gameNames(pgn, entries.get(id)), expected);
      const [summary] = gameListing(entries, [
        { testId: id, names, result: "1-0" },
      ]);
      assert.deepEqual(summary.names, expected);
      games.push(summary);
    }
  }
  const page = (name, outcome) =>
    archivePage({ tests, games }, name, 0, outcome);
  assert.equal(page("lewm-chess").total, 4);
  assert.equal(page("super-jepafish", "super-jepafish-w").total, 3);
  assert.equal(
    page("classic-benchmark-nnue", "classic-benchmark-nnue-l").total,
    3,
  );
  assert.equal(page("benchmark-nnue-384-1m").total, 2);
  assert.equal(page("classic-jepafish").total, 4);
  assert.equal(page("jepafish-384-1m").total, 2);
});

test("completed pairings wait for verified replay batches without inventing rows", () => {
  const results = [
    ...matches,
    { ...match(900, lewm, current), w: 0, d: 0, l: 2 },
  ];
  const before = arenaCatalogue(original, legacy, [], pilots, results);
  assert.equal(before.entries.get(900).test.pending, true);
  assert.equal(before.entries.get(900).games, undefined);
  const published = {
    test: match(900, lewm, current),
    games: [{ testId: 900 }],
  };
  const after = arenaCatalogue(
    original,
    legacy,
    [],
    [...pilots, published],
    results,
  );
  assert.equal(after.entries.get(900).test.pending, undefined);
  assert.equal(after.entries.get(900).games.length, 1);
  assert.equal(after.tests.length, before.tests.length);
});

test("family highlights resolve to the original Arena positions and replay numbers", async () => {
  const { familyTest, familyMatch, familySource } = await import("./family-archive.js");
  const { telemetry } = await import("./games.js");
  const wins = JSON.parse(readFileSync("small-wins.json","utf8"));
  for (const family of ["minnow","guppy"]) {
    const text = gunzipSync(readFileSync("public/"+family+"/games.pgn.gz")).toString();
    for (const win of wins.filter(g=>g.test.startsWith(family+"-"))) {
      const id = familyTest(win.test);
      assert.equal(familySource(id),family);
      assert.equal(matchEvent(id),"long");
      const games = familyMatch(text,id);
      assert.equal(games.length,100);
      const snapshot = games[win.game-1];
      assert.equal(snapshot.id,id+"-"+win.game);
      const game = telemetry(snapshot);
      assert.equal(game.moves[win.ply].before,win.fen);
      assert.equal(game.moves[win.ply].lan,win.move);
      assert.ok(snapshot.names.includes(win.engine));
    }
  }
  assert.equal(familyTest("minnow-35"),null);
  assert.ok(!familySource(96035));
});

test("Games includes all Minnow and Guppy matches in the common list and filters", () => {
  const family = JSON.parse(gunzipSync(readFileSync("public/arena384/family-games.bin")));
  const tests = family.map(({test}) => test);
  const games = family.flatMap(({games}) => games);
  assert.equal(tests.length,70);
  assert.equal(new Set(games.map(g=>g.id)).size,7000);
  for (const key of ["jepaguppy","jepaminnow","nnue-guppy-benchmark","nnue-minnow-benchmark"]) {
    assert.equal(archivePage({tests,games},key,0).total,1800);
  }
  games.unshift({id:"1135-1",names:["JEPAfish 384 (1M)","Benchmark NNUE 384 (1M)"]});
  const page=archivePage({tests,games},"",0);
  assert.equal(page.total,7001);
  assert.deepEqual(page.rows.slice(0,3).map(g=>g.id),["1135-1","90000-1","96000-1"]);
});

test("Saved family searches follow the right side and never replace match reports", async () => {
  const { familyMatch } = await import("./family-archive.js");
  const { telemetry } = await import("./games.js");
  const { replayRoot, recordedRoot } = await import("./match-view.js");
  const read = path => gunzipSync(readFileSync(new URL("./public/"+path, import.meta.url))).toString();
  for (const [family,start] of [["minnow",90000],["guppy",96000]]) {
    const pgn = read(family+"/games.pgn.gz");
    const ids = new Set();
    for (let batch=0;batch<3;batch++) {
      const data = JSON.parse(read(family+"/search-"+batch+".bin"));
      assert.equal(Object.keys(data).length,600);
      for (const [key,entry] of Object.entries(data)) {
        assert.equal(Math.floor((Number(key.split("-")[0])-start+1)/12),batch);
        ids.add(key);
        assert.equal(entry.matched.length,entry.lines.length);
        assert.ok(/^[01]+$/.test(entry.matched));
        assert.ok(entry.lines.every(line=>/^[1-9]\d* \d+( [a-h][1-8][a-h][1-8][qrbn]?)+$/.test(line)));
      }
      const testId=start+[0,11,33][batch];
      const games=familyMatch(pgn,testId);
      for (const snapshot of games.slice(0,2)) {
        const recomputed=data[snapshot.id];
        const game=telemetry({...snapshot,recomputed});
        const side=recomputed.side;
        assert.equal(snapshot.names[side],"JEPA"+family);
        assert.equal(recomputed.lines.length,Math.ceil((game.moves.length-side)/2));
        const ply=16+side;
        const root=replayRoot(game,ply);
        assert.equal(root.analysis.saved,true);
        if (root.analysis.matched) assert.equal(root.analysis.pv[0],game.moves[ply].lan);
        assert.equal(root.frames[0].fen,game.positions[ply]);
        assert.equal(root.frames[1].move.lan,root.analysis.pv[0]);
        assert.deepEqual(root.report,recordedRoot(game,ply).report);
        assert.equal(replayRoot(game,ply+1).analysis,undefined);
        assert.equal(replayRoot(game,game.moves.length).analysis,undefined);
      }
    }
    assert.equal(ids.size,1800);
  }
});
