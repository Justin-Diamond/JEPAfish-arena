import { test } from "node:test";
import assert from "node:assert/strict";
import field from "./public/arena384/field.json" with { type: "json" };
import { logoFor } from "./badges.js";
import { describeEngine, displayProfile, fieldRoles, profileKey, recordsFor } from "./engine-profiles.js";
import { ratedLabel } from "./games.js";
import { trainingGames } from "./training-games.js";
import {
  arenaName,
  comparisonsFor,
  FISH,
  FLAGSHIP,
  isVariant,
  nextOrder,
  sortStandings,
  STOCKFISH_2400,
  standings,
} from "./four-leaderboard.js";

const benchmark = "Benchmark NNUE 384 (1M)";
const large = "JEPAfish Large";
const leg = {
  id: 713,
  dev: FISH,
  base: benchmark,
  w: 44,
  d: 30,
  l: 26,
  games: 100,
  scorePct: 59,
  devStats: { depth: 7, ms: 19.2, acpl: 17.1, nodes: 22001 },
  baseStats: { depth: 6.5, ms: 20, acpl: 17.8, nodes: 21002 },
};
const names = [
  FISH,
  "Classic JEPAfish",
  benchmark,
  "Classic Benchmark NNUE",
  "Blind JEPAfish",
  "Blind Benchmark NNUE",
  large,
];
const data = {
  rows: names.map((name, i) => ({
    name,
    elo: [2300, 2200, 2310, 2260, 2290, 2240, 2310][i],
    rank: [3, 7, 2, 5, 4, 6, 1][i],
  })),
  counts: { pairings: 21, expectedPairings: 21 },
  poolComplete: true,
  matches: [leg],
  directMatches: { jepaVsNnue: leg },
  poolGaps: {
    jepaVsNnue: { delta: -10, lo: -31, hi: 11 },
    largeVsJepa: { delta: 10, lo: -10, hi: 30 },
  },
};

test("New, blind, large and historical competitors retain separate identities", () => {
  assert.deepEqual(names.map(arenaName), [
    "JEPAfish",
    "Classic JEPAfish",
    "NNUE Benchmark",
    "NNUE Benchmark (4 labels)",
    "Latent JEPAfish",
    "Latent NNUE",
    "JEPAfish Large",
  ]);
});

test("Stockfish profiles distinguish the requested setting from the fitted rating", () => {
  const uncapped = "Stockfish 19";
  for (const [key, title, slug] of [
    [uncapped, "Stockfish 19 · No Elo cap", "stockfish-19"],
    [STOCKFISH_2400, "Stockfish 19 · 2,400 setting", "stockfish-19-2400"],
  ]) {
    assert.equal(arenaName(key), title);
    assert.equal(displayProfile(key), title);
    assert.equal(profileKey(key), slug);
    assert.equal(logoFor(title), "./logos/stockfish.png");
    assert.equal(isVariant(key), false);
    assert.equal(describeEngine(key).description, describeEngine(uncapped).description);
    assert.deepEqual(trainingGames(key), trainingGames(uncapped));
  }
  assert.match(describeEngine(STOCKFISH_2400).play, /UCI_LimitStrength.*UCI_Elo.*2,400/);
  assert.match(fieldRoles[STOCKFISH_2400], /Arena rating.*selected time control/);
  for (const level of [1900, 2200, 2500, 2800]) {
    const key = `Stockfish 19 (${level})`;
    assert.equal(arenaName(key), key);
    assert.equal(ratedLabel(key), `Stockfish 19 · ${level.toLocaleString("en-US")} limit`);
  }
});

test("Stockfish settings keep distinct standings, opponent records and replays in both views", () => {
  const uncapped = "Stockfish 19";
  const event = {
    poolComplete: true, counts: {pairings: 3, expectedPairings: 3},
    rows: [
      {name: STOCKFISH_2400, rank: 3, elo: 2180},
      {name: FLAGSHIP, rank: 2, elo: 2321},
      {name: uncapped, rank: 1, elo: 2920},
    ],
    matches: [
      {...leg, id: 1, dev: FLAGSHIP, base: uncapped},
      {...leg, id: 2, dev: FLAGSHIP, base: STOCKFISH_2400},
      {...leg, id: 3, dev: STOCKFISH_2400, base: uncapped},
    ],
  };
  for (const expanded of [false, true]) {
    const {rows} = standings(event, "", expanded);
    assert.deepEqual(rows.map(r => r.engine.name), [uncapped, FLAGSHIP, STOCKFISH_2400]);
    const ascending = sortStandings(rows, {key: "elo", direction: "ascending"});
    assert.equal(ascending[0].engine.elo, 2180);
    const {subject, rows: opponents} = standings(event, STOCKFISH_2400, expanded);
    assert.equal(subject.rank, 3);
    assert.deepEqual(opponents.map(r => [r.result.id, r.result.w]), [[3, 44], [2, 26]]);
    const fish = standings(event, FLAGSHIP, expanded);
    assert.deepEqual(fish.rows.map(r => r.result.id), [1, 2]);
  }
  const games = recordsFor(FLAGSHIP, event.matches);
  assert.deepEqual(games.map(g => g.opponent), [arenaName(uncapped), arenaName(STOCKFISH_2400)]);
  assert.deepEqual(recordsFor(STOCKFISH_2400, event.matches).map(g => g.id), [2, 3]);
});

test("Completed standings use pool Elo, with supplied ranks breaking ties", () => {
  const { rows, complete } = standings(data, "");
  assert.equal(complete, true);
  assert.deepEqual(
    rows.map(({ engine }) => engine.rank),
    [1, 2, 3, 4, 5, 6, 7],
  );
  assert.equal(rows[2].engine.name, FISH);
  assert.equal(data.rows[0].name, FISH);
});

test("The compact view keeps the main JEPAfish and external engines with original standings", () => {
  const all = standings(field, "", true);
  const compact = standings(field, "", false);
  const hidden = all.visible.filter(r => !compact.visible.includes(r));
  assert.deepEqual(hidden.map(r => r.name).sort(), [
    "Benchmark NNUE 384 (1M)", "Blind Benchmark NNUE", "Blind JEPAfish",
    "Classical Benchmark", "Classic Benchmark NNUE", "Super JEPAfish",
    "Oracle JEPAfish", "Searchless JEPAfish", "Super Blind JEPAfish",
  ].sort());
  for (const name of [FLAGSHIP, "ChessJEPA Difference", "LeWM-Chess", "Weiss 2"]) {
    assert.equal(isVariant(name), false);
    assert.ok(compact.visible.some(r => r.name === name));
  }
  assert.equal(compact.complete, all.complete);
  assert.deepEqual(compact.rows, all.rows.filter(r => !hidden.includes(r.engine)));
  assert.deepEqual(standings(field, benchmark, false), compact);
});

test("Filtering opponents preserves head-to-head stats and the selected engine’s full record", () => {
  for (const selected of [FLAGSHIP, "LeWM-Chess", "Smallbrain 7"]) {
    const compact = standings(field, selected, false);
    const all = standings(field, selected, true);
    assert.equal(compact.subject, all.subject);
    assert.deepEqual(compact.rows, all.rows.filter(r => !isVariant(r.engine.name)));
    assert.ok(compact.rows.every(r => compact.visible.includes(r.engine)));
    assert.equal(standings(field, selected, true).rows.length, field.rows.length - 1);
  }
});

test("Column choices toggle direction and preserve Elo order on ties", () => {
  const { rows } = standings(field);
  const initial = nextOrder(null, "elo");
  assert.equal(initial.direction, "descending");
  assert.deepEqual(sortStandings(rows, initial), rows);
  const first = nextOrder(initial, "parameters");
  assert.equal(first.direction, "ascending");
  const second = nextOrder(first, "parameters");
  assert.equal(second.direction, "descending");
  const bySize = sortStandings(rows, first);
  assert.equal(bySize[0].engine.parameters, 0);
  assert.equal(sortStandings(rows, second)[0].engine.parameters,
    Math.max(...field.rows.map(r => r.parameters)));
  const tied = list => list.filter(({engine}) => engine.parameters === 148033);
  assert.deepEqual(tied(bySize), tied(rows));
  assert.deepEqual(tied(sortStandings(rows, second)), tied(rows));
  assert.deepEqual(rows.map(({engine}) => engine.rank), field.rows.map(r => r.rank));
});

test("Missing readings stay below numeric results in either direction", () => {
  const rows = [null, 10.5, undefined, 0, 2.3].map(ms => ({ result: { ms } }));
  const byTime = nextOrder(null, "ms");
  const times = order => sortStandings(rows, order).map(r => r.result.ms);
  assert.deepEqual(times(byTime), [0, 2.3, 10.5, null, undefined]);
  assert.deepEqual(times(nextOrder(byTime, "ms")), [10.5, 2.3, 0, null, undefined]);
});

test("Training game sorting respects reported caps and excludes missing counts from the numeric order", () => {
  const ranked = ["Stockfish 19", "LeWM-Chess", "Super JEPAfish", "ChessJEPA Difference", "Weiss 2"]
    .map(name => ({ engine: { name } }));
  const training = nextOrder(null, "training");
  const names = order => sortStandings(ranked, order).map(r => r.engine.name);
  assert.deepEqual(names(training),
    ["Super JEPAfish", "ChessJEPA Difference", "LeWM-Chess", "Stockfish 19", "Weiss 2"]);
  assert.deepEqual(names(nextOrder(training, "training")),
    ["LeWM-Chess", "ChessJEPA Difference", "Super JEPAfish", "Stockfish 19", "Weiss 2"]);
});

test("Head-to-head sorting uses selected records and move statistics, but opponent size and Elo", () => {
  for (const selected of ["Super JEPAfish", "Stockfish 19", "Weiss 2"]) {
    const { rows } = standings(field, selected);
    for (const key of ["w","d","l","games","scorePct","ms","depth","nodes","acpl","mb","parameters","rank","elo"]) {
      const read = ({ result, engine }) => {
        if (["mb","parameters","rank","elo"].includes(key)) return engine[key];
        if (["ms","depth","nodes","acpl"].includes(key)) return result?.player?.[key];
        return result?.[key];
      };
      const values = rows.map(read).filter(Number.isFinite).sort((a,b) => a - b);
      for (const direction of ["ascending", "descending"]) {
        const sorted = sortStandings(rows, { key, direction });
        assert.ok(!sorted.some(r => r.engine.name === selected));
        assert.deepEqual(sorted.map(read).slice(0,values.length),
          direction === "ascending" ? values : values.slice().reverse(), selected + " " + key);
      }
    }
  }
});

test("Live Elo sorts the rated field, keeps unplayed engines last and preserves head-to-head ranks", () => {
  const partial = {
    ...data, poolComplete: false, provisional: true,
    rows: data.rows.map((row) => row.name === large ? { ...row, rank: null, elo: null } : row),
  };
  for (const subject of ["", FISH]) {
    const { complete, rows } = standings(partial, subject);
    assert.equal(complete, false);
    assert.equal(rows[0].engine.name, benchmark);
    assert.equal(rows.at(-1).engine.name, large);
    assert.equal(rows[0].engine.rank, 2);
    assert.equal(comparisonsFor(partial, complete).find(r=>r.key==="jepaVsNnue").gap.delta, -10);
  }
});

test("Unrated snapshots fall back to alphabetical order and ignore stale scores", () => {
  const inProgress = {
    ...data,
    counts: { pairings: 20, expectedPairings: 21 },
  };
  for (const partial of [inProgress, { ...data, poolComplete: false }]) {
    const { rows, complete } = standings(partial);
    assert.equal(complete, false);
    assert.equal(arenaName(rows[0].engine.name), "Classic JEPAfish");
    assert.equal(
      comparisonsFor(partial, complete).every((row) => !row.gap),
      true,
    );
    assert.equal(comparisonsFor(partial, complete).find(r=>r.key==="jepaVsNnue").result.scorePct, 59);
  }
});

test("Head-to-head results flip records, time, depth, ACPL and nodes with the subject", () => {
  const results = standings(data, benchmark);
  const row = results.rows.find((r) => r.engine.name === FISH);
  assert.equal(results.subject.name, benchmark);
  assert.equal(results.rows.length, names.length - 1);
  assert.equal(
    results.rows.find((r) => r.engine.name === large).result,
    undefined,
  );
  assert.deepEqual(row.result, {
    id: 713,
    opponent: FISH,
    games: 100,
    w: 26,
    d: 30,
    l: 44,
    scorePct: 41,
    player: leg.baseStats,
    other: leg.devStats,
  });
  assert.equal(
    standings(data, FISH).rows.find((r) => r.engine.name === benchmark).result
      .player,
    leg.devStats,
  );
});

test("Every selected engine's overall record matches its opponent rows in both directions", () => {
  const views = new Map(field.rows.map(({ name }) => [name, standings(field, name)]));
  for (const [name, { subject, rows }] of views) {
    assert.equal(subject.name, name);
    assert.equal(rows.length, field.rows.length - 1);
    assert.ok(!rows.some(({ engine }) => engine.name === name));
    for (const key of ["games", "w", "d", "l"]) {
      const total = rows.reduce((sum, { result }) => sum + (result?.[key] ?? 0), 0);
      assert.equal(total, subject[key], name + " " + key);
    }
    for (const { engine, result } of rows) {
      if (!result) continue;
      const reversed = views.get(engine.name).rows.find((r) => r.engine.name === name).result;
      assert.equal(result.id, reversed.id);
      assert.equal(result.w, reversed.l);
      assert.equal(result.d, reversed.d);
      assert.equal(result.scorePct + reversed.scorePct, 100);
      assert.equal(result.player, reversed.other);
    }
  }
});

test("Direct scores and paired pool intervals stay independent, with optional width comparison", () => {
  const rows = comparisonsFor(data, true);
  assert.equal(rows.length, 6);
  assert.equal(rows[0].key,"regularBenchmarkVsTiny");
  assert.equal(rows[1].result.scorePct, 59);
  assert.deepEqual(rows[1].gap, data.poolGaps.jepaVsNnue);
  assert.equal(rows[5].first, large);
  assert.equal(rows[5].second, "JEPAfish");
  assert.deepEqual(rows[5].gap, data.poolGaps.largeVsJepa);
  assert.equal(rows[5].result, null);
  assert.equal(
    comparisonsFor({ ...data, rows: data.rows.slice(0, -1) }, false).length,
    5,
  );
});

test("the flagship profile and its opponent use the live and fixed windows",()=>{
  assert.equal(profileKey("Super JEPAfish"),"jepafish-live-predictor");
  assert.equal(profileKey(FISH),"jepafish");
  const j=describeEngine("Super JEPAfish");
  assert.equal(j.live,"One forecast per turn");
  assert.equal(displayProfile(j.peer),"NNUE · fixed window");
  assert.equal(describeEngine(j.peer).live,"No JEPA");
  assert.match(describeEngine(j.peer).play,/fixed ±40 centipawn window/);
  assert.equal(describeEngine(j.peer).concepts,"12 concepts per side");
  assert.equal(displayProfile(describeEngine(FISH).peer),"NNUE Benchmark");
  assert.equal(describeEngine("Super Blind JEPAfish").concepts,"No concept labels");
  assert.equal(describeEngine("Blind JEPAfish").live,"Training only");
  assert.equal(displayProfile("Classical Benchmark"),"Classical Eval Benchmark");
});

import rated from "./public/arena384/rated-field.json" with { type: "json" };

test("The external field and NNUE Benchmark always determine JEPAfish's rating", () => {
  const main = standings(rated, "", false);
  assert.equal(main.visible.length, 19);
  assert.equal(main.complete, true);
  const plus = standings(rated, "", true);
  assert.equal(plus.visible.length, 27);
  const flagship = plus.visible.find(row => row.name === "Super JEPAfish");
  assert.deepEqual([flagship.rank, flagship.games, flagship.elo], [11, 1800, 2709]);
  assert.deepEqual(standings(rated, "Super JEPAfish", true).rows, standings(rated, "Super JEPAfish", false).rows);
  assert.equal(standings(rated, "Classic Benchmark NNUE", false).rows.length, 18);
  const external = main.visible.filter(r=>r.name !== "Super JEPAfish" && r.name !== "Classic Benchmark NNUE");
  for (const engine of rated.variants) {
    const {rows} = standings(rated, engine.name, true);
    const expected = external.map(r => r.name);
    if (engine.counterpart) expected.push(engine.counterpart);
    assert.deepEqual(rows.map(r => r.engine.name).sort(),expected.sort());
    assert.equal(engine.games, 100 * expected.length);
    for (const key of ["w","d","l"]) {
      assert.equal(rows.reduce((n,r)=>n+r.result[key],0),engine[key]);
    }
  }
});

import ratedSpeed from "./public/arena384/rated-speed-field.json" with { type: "json" };

test("Speed uses the same player pools, with its own results and a fixed Stockfish reference", () => {
  assert.equal(ratedSpeed.calibration.proxy,true);
  assert.equal(ratedSpeed.counts.games,17100);
  assert.equal(ratedSpeed.rows.find(r=>r.name==="Super JEPAfish").elo,2558);
  const all = d => standings(d,"",true).visible.map(r=>r.name).sort();
  assert.deepEqual(all(ratedSpeed),all(rated));
  for (const player of all(rated)) {
    const rivals = d => standings(d,player,true).rows.map(r=>r.engine.name).sort();
    assert.deepEqual(rivals(ratedSpeed),rivals(rated));
    const {subject,rows} = standings(ratedSpeed,player,true);
    for (const k of ["w","d","l"]) assert.equal(subject[k], rows.reduce((sum,r)=>sum+r.result[k],0));
    assert.equal(subject.games,100*rows.length);
  }
});

import { withMinnows } from "./minnow.js";
import minnowStudy from "./public/minnow/results.json" with { type: "json" };

test("Minnows receive isolated supplemental rows and no existing record changes", () => {
  const before = JSON.stringify(rated);
  const data = withMinnows(rated, minnowStudy);
  assert.equal(JSON.stringify(rated), before);
  assert.equal(data.variants.length, rated.variants.length+2);
  assert.equal(data.variantMatches.length, rated.variantMatches.length+35);
  assert.deepEqual(standings(data,"",false),standings(rated,"",false));
  for (const row of [...rated.rows,...rated.variants]) {
    assert.deepEqual(standings(data,row.name,true).rows,standings(rated,row.name,true).rows);
  }
  for (const name of ["JEPAminnow","NNUE Minnow Benchmark"]) {
    const {subject,rows} = standings(data,name,true);
    assert.equal(subject.parameters,9253);
    assert.equal(trainingGames(name).total,20000);
    assert.equal(subject.games,1800);
    assert.equal(rows.length,18);
    assert.equal(recordsFor(name,data.variantMatches).length,18);
    assert.ok(isVariant(name));
    for (const {engine,result} of rows) {
      assert.ok(engine.name in minnowStudy.fixed || engine.name===subject.counterpart);
      assert.ok(result.id.startsWith("minnow-"));
      assert.equal(result.games,100);
    }
    for (const k of ["w","d","l"]) assert.equal(rows.reduce((v,r)=>v+r.result[k],0),subject[k]);
  }
});

test("The family leaderboard exposes exactly three complete pairs and no pilot ratings", async () => {
  const {default:field}=await import("./public/arena384/family-field.json",{with:{type:"json"}});
  const {default:guppy}=await import("./public/guppy/results.json",{with:{type:"json"}});
  const {default:summary}=await import("./family-summary.json",{with:{type:"json"}});
  const data=withMinnows(withMinnows(field,minnowStudy),guppy,"guppy");
  const visible=standings(data,"",false).visible;
  assert.equal(visible.length,23);
  const expanded=standings(data,"",true).visible;
  assert.deepEqual(expanded.filter(r=>!visible.includes(r)).map(r=>r.name).sort(),["Oracle JEPAfish","Searchless JEPAfish"]);
  for(const name of ["Oracle JEPAfish","Searchless JEPAfish"]){
    const {subject,rows}=standings(data,name,true);
    assert.equal(subject.elo,summary.rated.variantRatings[name]);
    assert.equal(subject.games,1700);
    assert.equal(rows.length,17);
    assert.ok(rows.every(r=>["External","Policy"].includes(r.engine.group)));
  }
  assert.equal(data.provisional,false);
  assert.equal(visible.some(r=>r.name.startsWith("Super ")||r.name.startsWith("Blind ")),false);
  for (const [a,b,params,games] of [[FISH,"Benchmark NNUE 384 (1M)",148033,1000000],
    ["JEPAminnow","NNUE Minnow Benchmark",9253,20000],
    ["JEPAguppy","NNUE Guppy Benchmark",9253,10000]]) {
    for(const name of [a,b]){
      const {subject,rows}=standings(data,name,false);
      assert.equal(subject.games,1800);
      assert.equal(subject.parameters,params);
      assert.equal(trainingGames(name).total,games);
      assert.equal(rows.length,18);
      assert.equal(rows.filter(r=>[a,b].includes(r.engine.name)).length,1);
      assert.equal(subject.elo,summary.rated.ratings[name]??summary.rated.variantRatings[name]);
      for(const k of ["w","d","l"])assert.equal(subject[k],rows.reduce((n,r)=>n+r.result[k],0));
    }
  }
});
