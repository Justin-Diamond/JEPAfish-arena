// Pages has no OpenBench database. Keep each audited collection separate.
import report from "./championship.json";
import { archivePage, playerKey } from "./games.js";

export const official =
  import.meta.env.VITE_OFFICIAL === "1" ||
  !new URLSearchParams(location.search).has("lab");
const direct = report.matches.find((m) => m.name === "Benchmark NNUE");
export const participantKeys = report.rows.map((row) => playerKey(row.name));
export const openingReplay = { id: direct.id + "-1", ply: 24 };
// Keep the independent policy comparison outside the championship's tests,
// filters and standings. No supplemental game data is fetched on Arena load.
const extra = import.meta.glob("./supplement/index.json", {
  eager: true,
  import: "default",
})["./supplement/index.json"];
export const supplementalTests = extra?.tests ?? [];
export const isSupplement = (id) =>
  official && supplementalTests.some((t) => id === "lewm" || t.id === +id);
export const calibration = import.meta.glob("./calibration/index.json", {
  eager: true,
  import: "default",
})["./calibration/index.json"];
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
  if (id === openingReplay.id) return "benchmark";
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
    import.meta.env.BASE_URL + root + "/" + name + ".bin",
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
export async function allTests() {
  if (!official) return (await fetch("/api/tests")).json();
  return (await data()).tests;
}
export async function listGames(test, offset, outcome) {
  if (!official)
    return (
      await fetch("/api/replays?test=" + test + "&offset=" + offset)
    ).json();
  if (isSupplement(test)) {
    const games = await (extras ??= read("games", "supplement").catch((err) => {
      extras = null;
      throw err;
    }));
    return archivePage(
      { tests: supplementalTests, games },
      test === "lewm" ? "" : test,
      offset,
      outcome,
    );
  }
  if (isCalibration(test)) {
    const games = await (reference ??= read("games", "calibration").catch(
      (err) => {
        reference = null;
        throw err;
      },
    ));
    return archivePage({ tests: [calibration], games }, test, offset, outcome);
  }
  // Only Game Explorer needs the complete list. Arena opens a replay by
  // match and number from the small match index plus one ten-game batch.
  const summary = await data();
  const games =
    summary.games ??
    (await (listings ??= read("games").catch((err) => {
      listings = null;
      throw err;
    })));
  return archivePage({ tests: summary.tests, games }, test, offset, outcome);
}
export async function getGame(id) {
  if (!official) {
    const res = await fetch("/api/replays/" + id);
    if (!res.ok) throw Error("Unavailable game");
    return res.json();
  }
  // The original Stockfish win has a permanent link, outside the current
  // tournament index, totals, result filters and standings.
  let item;
  if (archived && id === historicId) {
    item = await read("historic");
  } else {
    const [testId, gameNumber] = id.split("-").map(Number);
    const extra = isSupplement(testId);
    const reference = isCalibration(testId);
    const test = reference
      ? calibration
      : (extra ? supplementalTests : (await data()).tests).find(
          (t) => t.id === testId,
        );
    if (
      !test ||
      !Number.isSafeInteger(gameNumber) ||
      gameNumber < 1 ||
      gameNumber > test.games
    )
      throw Error("Unknown game");
    const batch = await read(
      test.id + "-" + Math.floor((gameNumber - 1) / 10),
      reference ? "calibration" : extra ? "supplement" : "official",
    );
    item = batch.find((g) => g.gameNumber === gameNumber);
  }
  if (!item || item.testId + "-" + item.gameNumber !== id)
    throw Error("Archive data mismatch");
  const { testId, gameNumber } = item;
  const reports = [{}, {}];
  const frames = item.changes.map((changes) => {
    for (const [i, report] of changes) reports[i] = report;
    return { engines: [...reports] };
  });
  return { testId, gameNumber, pgn: item.pgn, frames };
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
