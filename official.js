import { familySource, familyMatch } from "./family-archive.js";
// Pages has no OpenBench database. Keep each audited collection separate.
import report from "./championship.json";
import { archiveFrames, archivePage, entrantKeys, playerKey, matchEvent } from "./games.js";
import {
  archivedName,
  archiveEntry,
  arenaCatalogue,
  gameListing,
  gameNames,
} from "./replay-archive.js";
export { archivedName };

export const official =
  import.meta.env.VITE_OFFICIAL === "1" ||
  !new URLSearchParams(location.search).has("lab");
const direct = report.matches.find((m) => m.name === "Benchmark NNUE");
export const participantKeys = [
  ...new Set([
    ...entrantKeys,
    "jepaminnow", "jepaguppy", "nnue-minnow-benchmark", "nnue-guppy-benchmark",
    ...report.rows.map((row) => playerKey(row.name)),
    ...report.rows.map((row) => playerKey(archivedName(row.name))),
    // Older experiment links refer to names retired from both fields.
    ...["Classic JEPAfish", "Classic Benchmark NNUE", "JEPAfish Large", "Super Benchmark NNUE"].map(playerKey),
    "lewm",
  ]),
];
export const openingReplay = (event) => ({
  id: event === "speed" ? "544-1" : "1135-1",
  ply: 24,
});
// The original LeWM batches retain their URLs but now belong to the field.
const extra = import.meta.glob("./supplement/index.json", {
  eager: true,
  import: "default",
})["./supplement/index.json"];
const lewmTests = extra?.tests ?? [];
export const supplementalTests = [];
export const isSupplement = () => false;
const originalCalibration = import.meta.glob("./calibration/index.json", {
  eager: true,
  import: "default",
})["./calibration/index.json"];
const calibrationEntry =
  originalCalibration && archiveEntry(originalCalibration, "calibration");
export const calibration = calibrationEntry?.test;
export const isCalibration = (id) =>
  official && !!calibration && calibration.id === +id;
const featured = calibration && calibration.id + "-" + calibration.gameNumber;
export const calibrationReplay =
  calibration &&
  "?test=" +
    calibration.id +
    "&game=" +
    calibration.gameNumber +
    "&ply=" +
    calibration.ply;
const historicId = "82-81";
const archived = !report.matches.some((m) => m.id === 82);
export const isHistorical = (game) =>
  official && archived && game.testId + "-" + game.gameNumber === historicId;

function projectionPack(id) {
  if (id === direct.id + "-1") return "benchmark";
  if (id === historicId) return "examples";
  if (id === featured) return "forecast";
  return null;
}
export function hasProjection(game, ply) {
  if (!official) return true;
  const id = game.testId + "-" + game.gameNumber;
  if (id === featured) return calibration.plies.includes(ply);
  return !!projectionPack(id);
}

let index, listings, extras, reference;
const examples = new Map();
async function read(name, root = "official") {
  const response = await fetch(
    import.meta.env.BASE_URL + root + "/" + name + ".bin" + (String(name).startsWith("search-") ? "?nodes=1" : ""),
    root === "arena384" && ["long", "index", "pilots", "calibrations", "reference"].includes(name)
      ? { cache: "no-store" }
      : undefined,
  );
  if (!response.ok) throw Error("Archive unavailable");
  const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).json();
}
function data() {
  return (index ??= read("index").catch((e) => {
    index = null;
    throw e;
  }));
}
const pendingMessage =
  "This match has finished. Its replays are still being verified and published. Please refresh shortly.";
// The standard tournament has its own immutable, complete catalogue. A
// missing file must not silently pair long-clock replays with speed ratings.
let longCatalogue;
async function updatedPool(name, speed) {
  const [pool, extra] = await Promise.all([read(name, "arena384"), read("fixed-index", "arena384")]);
  return pool.concat(extra.filter(({ test }) => (test.tc === "MT=20") === speed));
}
async function updatedMatches(speed) {
  const [archive, active] = await Promise.all(
    (speed ? ["field","fixed-speed-field"] : ["long-field","fixed-field"]).map(async file => {
      const response = await fetch(import.meta.env.BASE_URL+"arena384/"+file+".json", {cache:"no-store"});
      if (!response.ok) throw Error("Missing tournament data");
      return response.json();
    })
  );
  const matches = [...new Map([...archive.matches, ...active.matches].map(m => [m.id, m])).values()];
  return {...active, matches, counts: {...active.counts, pairings: matches.filter(m=>m.verified).length}};
}
function standardEvent() {
  return longCatalogue ??= Promise.all([
    updatedPool("long",false),
    updatedMatches(false),
    read("family-games","arena384"),
  ]).then(([pool, field, family]) => {
    const archive = arenaCatalogue([], [], pool, [], field.matches.filter(m => m.verified));
    if (!field.dashboardComplete || archive.tests.length !== field.counts.pairings ||
        archive.tests.some(t => t.pending || matchEvent(t.id) !== "long"))
      throw Error("The standard tournament archive is incomplete.");
    // Extend the browser only, leaving the rated round robin unchanged.
    for (const {test,games} of family) {
      if (!familySource(test.id) || archive.entries.has(test.id) || games.length !== test.games)
        throw Error("Invalid family game index");
      const entry = archiveEntry(test, familySource(test.id));
      archive.entries.set(test.id, {...entry, games});
      archive.tests.push(entry.test);
    }
    return archive;
  }).catch(error => {
    longCatalogue = null;
    throw error;
  });
}

let latest,
  inFlight,
  loadedAt = 0;
async function catalogue(force = false) {
  if (!force && latest && Date.now() - loadedAt < 20000) return latest;
  if (inFlight) return inFlight;
  inFlight = Promise.all([
    data(),
    updatedPool("index",true).catch(() => null),
    read("pilots", "arena384").catch(() => null),
    read("calibrations", "arena384").catch(() => []),
    read("reference", "arena384").catch(() => []),
    updatedMatches(true).catch(() => null),
  ])
    .then(([original, pool, pilots, calibrations, referenceGames, field]) => {
      // On a temporary outage, retain the last complete catalogue. A first
      // visit can still open the independent archives that did respond.
      if (latest && (!field || !pool || !pilots)) return latest;
      latest = arenaCatalogue(
        original.tests,
        lewmTests,
        pool ?? [],
        [...(pilots ?? []), ...calibrations, ...referenceGames],
        // A storage batch can mix promoted matches and retired trials. Only
        // the verified field can admit a pairing to the public listings.
        // Keep every entry addressable by ID, even during a field outage.
        field?.matches?.filter((match) => match.verified) ?? [],
      );
      loadedAt = Date.now();
      return latest;
    })
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}

async function findCatalogue(testId, event) {
  if ((testId > 0 ? matchEvent(testId) : event) === "long") return standardEvent();
  const previous = latest;
  let archive = await catalogue();
  const entry = archive.entries.get(testId);
  if (previous === archive && testId >= 497 && (!entry || entry.test.pending)) {
    archive = await catalogue(true);
  }
  return archive;
}

export async function allTests(event) {
  if (!official) return (await fetch("/api/tests")).json();
  return (await findCatalogue(null, event)).tests;
}

// Keep the current match available for next/previous and the Games list.
let cachedFamily;
function readFamily(testId) {
  if (cachedFamily?.testId === testId) return cachedFamily.games;
  const games = (async () => {
    const response = await fetch(import.meta.env.BASE_URL + familySource(testId) + "/games.pgn.gz");
    if (!response.ok) throw Error("Archive unavailable");
    const text = await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).text();
    return familyMatch(text, testId);
  })().catch(error => {
    if (cachedFamily?.games === games) cachedFamily = null;
    throw error;
  });
  cachedFamily = {testId, games};
  return games;
}

export async function listGames(test, offset, outcome, event) {
  if (!official)
    return (
      await fetch("/api/replays?test=" + test + "&offset=" + offset)
    ).json();
  if (isCalibration(test)) {
    const games = await (reference ??= read("games", "calibration").catch(
      (err) => {
        reference = null;
        throw err;
      },
    ));
    const entries = new Map([[calibration.id, calibrationEntry]]);
    return archivePage(
      { tests: [calibration], games: gameListing(entries, games) },
      test,
      offset,
      outcome,
    );
  }
  const { entries, tests } = await findCatalogue(+test, event);
  const direct = entries.get(+test);
  if (direct?.test.pending)
    return { total: 0, rows: [], pending: pendingMessage };

  // A direct pilot link can be replayed without admitting it into the field.
  const selected = direct ? [direct.test] : tests;
  const sources = new Set(selected.map((t) => entries.get(t.id).source));
  const [original, lewm] = await Promise.all([
    sources.has("official")
      ? (listings ??= data()
          .then((summary) => summary.games ?? read("games"))
          .catch((err) => {
            listings = null;
            throw err;
          }))
      : [],
    sources.has("supplement")
      ? (extras ??= read("games", "supplement").catch((err) => {
          extras = null;
          throw err;
        }))
      : [],
  ]);
  const ids = new Set(selected.map((t) => t.id));
  const games = [
    ...selected.flatMap((t) => entries.get(t.id).games ?? []),
    ...lewm.filter(
      (g) => ids.has(g.testId) && entries.get(g.testId).source === "supplement",
    ),
    ...original.filter(
      (g) => ids.has(g.testId) && entries.get(g.testId).source === "official",
    ),
  ];
  const filter =
    test === "fish"
      ? "classic-jepafish"
      : test === "benchmark"
        ? "classic-benchmark-nnue"
        : test === "lewm"
          ? "lewm-chess"
          : test;
  const page = archivePage(
    { tests: selected, games: gameListing(entries, games) },
    filter,
    offset,
    outcome,
  );
  return direct && !direct.rated && !familySource(test) ? {...page, trial:direct.test} : page;
}

// Batch six matches per download. Never make PGN playback depend on analysis.
let lastSearchBatch;
async function withSearch(game) {
  const name=familySource(game.testId);
  const side=game.names.indexOf("JEPA"+name);
  if(side<0) return game;
  const batch=Math.floor((game.testId%100+1)/12);
  const file=name+"/search-"+batch;
  try {
    if(lastSearchBatch?.file!==file) lastSearchBatch={file, data:read("search-"+batch,name)};
    const entry=(await lastSearchBatch.data)[game.id];
    if(entry?.side===side) return {...game,recomputed:entry};
  } catch {
    if(lastSearchBatch?.file===file) lastSearchBatch=null;
  }
  return game;
}

export async function getGame(id) {
  if (!official) {
    const res = await fetch("/api/replays/" + id);
    if (!res.ok) throw Error("Unavailable game");
    return res.json();
  }
  let item, entry;
  if (archived && id === historicId) {
    item = await read("historic");
  } else {
    const [testId, gameNumber] = id.split("-").map(Number);
    if (familySource(testId)) {
      const game = (await readFamily(testId))[gameNumber-1];
      if (!game || game.id !== id) throw Error("Unknown game");
      return withSearch(game);
    }
    if (isCalibration(testId)) {
      entry = calibrationEntry;
    } else if (testId < 497) {
      // The original archives need only their short index and one PGN batch.
      const lewm = lewmTests.find((t) => t.id === testId);
      const raw = lewm ?? (await data()).tests.find((t) => t.id === testId);
      if (raw) entry = archiveEntry(raw, lewm ? "supplement" : "official");
    } else {
      entry = (await findCatalogue(testId)).entries.get(testId);
    }
    if (
      !entry ||
      !Number.isSafeInteger(gameNumber) ||
      gameNumber < 1 ||
      gameNumber > entry.test.games
    )
      throw Error("Unknown game");
    if (entry.test.pending) throw Error(pendingMessage);
    const batch = await read(
      testId >= 94000 && testId <= 94018 ? String(testId) : testId + "-" + Math.floor((gameNumber - 1) / 10),
      entry.source,
    );
    item = batch.find((g) => g.gameNumber === gameNumber);
  }
  if (!item || item.testId + "-" + item.gameNumber !== id)
    throw Error("Archive data mismatch");
  const { testId, gameNumber } = item;
  return {
    testId,
    gameNumber,
    matchGames: entry?.test.games,
    pgn: item.pgn,
    frames: item.changes ? archiveFrames(item) : [],
    names: gameNames(item.pgn, entry),
  };
}
export async function getProjection(url, signal) {
  if (!official) {
    const response = await fetch(url, { signal });
    return response.ok ? response.json() : null;
  }
  const [, , , test, game, ...parts] = url.split("/");
  const key = parts.join("/");
  const file = projectionPack(test + "-" + game);
  if (!file) return null;
  if (!examples.has(file))
    examples.set(
      file,
      read(file, file === "forecast" ? "calibration" : "official"),
    );
  return (await examples.get(file))[key] ?? null;
}
