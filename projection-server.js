import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { lstatSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { Chess } from "chess.js";

const engine = "engine/jepa.exe";
const cache = new Map();
const inFlight = new Map();
const ids =
  /^\/([1-9]\d{0,8})\/([1-9]\d{0,6})\/(0|[1-9]\d{0,3})(?:\/(chosen))?$/;

function file(path, limit) {
  const stat = lstatSync(path);
  if (!stat.isFile() || stat.size > limit) throw Error("Invalid file");
  return stat;
}

function json(path) {
  file(path, 8 * 1024 * 1024);
  return JSON.parse(readFileSync(path, "utf8").replace(/^\uFEFF/, ""));
}

function verified(path, digest) {
  if (!/^[a-f0-9]{64}$/.test(digest)) return false;
  file(path, 2 * 1024 * 1024);
  return (
    createHash("sha256").update(readFileSync(path)).digest("hex") === digest
  );
}

function concepts(values) {
  return (
    Array.isArray(values) &&
    values.length === 4 &&
    values.every(
      (pair) =>
        Array.isArray(pair) && pair.length === 2 && pair.every(Number.isFinite),
    )
  );
}

function validHorizon(model, horizon) {
  // These controls have a current evaluator only. A previous engine's
  // prediction in a malformed or stale frame cannot belong to this player.
  if (
    [
      "hq-baseline.nnue",
      "large-baseline.nnue",
      "million-baseline.nnue",
    ].includes(model)
  )
    return false;
  if (model === "flex.nnue") return [2, 4, 8].includes(horizon);
  if (["flex6.nnue", "large-fish.nnue", "JEPAfish-v1.nnue"].includes(model))
    return [4, 6, 8].includes(horizon);
  if (model === "fixed6.nnue") return horizon === 6;
  return horizon === 4;
}

// Worker PGNs start at the standard initial board. Derive only the position
// *before* the searched move. The projector never receives the actual continuation.
export function projectionSource(
  game,
  manifest,
  testId,
  gameNumber,
  ply,
  chosen = false,
) {
  if (game.testId !== testId || game.gameNumber !== gameNumber) return null;
  const color = ply % 2;
  const side = color === (gameNumber - 1) % 2 ? "dev" : "base";
  const report = game.frames?.[ply]?.engines?.[color];
  const model = manifest.config[side + "_model"];
  if (
    report?.ply !== ply ||
    !validHorizon(model, report.horizon) ||
    !concepts(report.forecast) ||
    report.mode !== manifest.config[side + "_mode"] ||
    report.mode === "external" ||
    typeof model !== "string" ||
    !/^[A-Za-z0-9][A-Za-z0-9_-]{0,79}\.nnue$/.test(model)
  )
    return null;
  const board = new Chess();
  board.loadPgn(game.pgn.trim());
  const headers = board.getHeaders();
  if (
    headers.FEN ||
    headers[color ? "Black" : "White"] !== manifest.config[side + "_label"]
  )
    return null;
  const fen = board.history({ verbose: true })[ply]?.before;
  if (!fen) return null;
  const source = {
    fen,
    model,
    ply,
    horizon: report.horizon,
    forecast: report.forecast,
    side,
  };
  if (!chosen) return source;
  if (
    !["guided", "foresight"].includes(report.mode) ||
    typeof report.pv !== "string"
  )
    return null;
  // The worker writes SAN with "8." or "8..." before the first move.
  // Only a legal first PV move can become part of the native command.
  const first = report.pv
    .trim()
    .replace(/^\d+\.(?:\.\.)?\s*/, "")
    .split(/\s+/, 1)[0];
  try {
    source.candidate = new Chess(fen).move(first, { strict: true }).lan;
  } catch {
    return null;
  }
  if (report.mode === "foresight" && report.forecastDeltaCp != null) {
    if (!Number.isSafeInteger(report.forecastDeltaCp)) return null;
    source.deltaCp = (color ? -1 : 1) * report.forecastDeltaCp;
  }
  return source;
}

export function validateProjection(raw, source) {
  if (
    !validHorizon(source.model, source.horizon) ||
    raw?.horizon !== source.horizon ||
    !Array.isArray(raw.moves) ||
    raw.moves.length !== source.horizon ||
    !Number.isSafeInteger(raw.candidates) ||
    raw.candidates < 1 ||
    ![raw.mse, raw.copyMse].every((v) => Number.isFinite(v) && v >= 0) ||
    !concepts(raw.forecast)
  )
    return null;
  const chosen = source.candidate != null;
  if (chosen) {
    if (
      raw.candidate !== source.candidate ||
      !Number.isSafeInteger(raw.expectedCp) ||
      !Number.isSafeInteger(raw.deltaCp) ||
      (source.deltaCp != null && raw.deltaCp !== source.deltaCp)
    )
      return null;
  } else if (
    raw.candidate != null ||
    raw.forecast
      .flat()
      .some((v, i) => Math.abs(v - source.forecast.flat()[i]) > 0.11)
  )
    return null;
  const board = new Chess(source.fen);
  try {
    const line = chosen ? [source.candidate, ...raw.moves] : raw.moves;
    for (const move of line) {
      if (
        typeof move !== "string" ||
        !/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(move) ||
        board.isGameOver()
      )
        return null;
      const played = board.move({
        from: move.slice(0, 2),
        to: move.slice(2, 4),
        promotion: move[4],
      });
      if (played.lan !== move) return null;
    }
  } catch {
    return null;
  }
  const { fen, model, ply } = source;
  const { moves, horizon, mse, copyMse, candidates, forecast } = raw;
  return {
    moves,
    horizon,
    mse,
    copyMse,
    candidates,
    forecast,
    fen,
    model,
    ply,
    ...(chosen && {
      candidate: raw.candidate,
      expectedCp: raw.expectedCp,
      deltaCp: raw.deltaCp,
    }),
  };
}

function project(source) {
  return new Promise((done) => {
    const child = execFile(
      resolve(engine),
      [],
      {
        windowsHide: true,
        shell: false,
        timeout: 5000,
        maxBuffer: 65536,
      },
      (err, text) => {
        if (err || !text.startsWith("projection ")) return done(null);
        try {
          done(
            validateProjection(
              JSON.parse(text.slice("projection ".length)),
              source,
            ),
          );
        } catch {
          done(null);
        }
      },
    );
    child.stdin.on("error", () => done(null));
    child.stdin.end(
      "setoption name Model value models/" +
        source.model +
        "\n" +
        "position fen " +
        source.fen +
        "\nproject" +
        (source.candidate ? " " + source.candidate : "") +
        "\nquit\n",
    );
  });
}

async function lookup(test, game, ply, chosen) {
  const key = test + "-" + game;
  let data;
  try {
    data = json("runs/replays/" + key + ".json");
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    data = json("feed.json");
  }
  const manifest = json("runs/match-" + test + ".json");
  const source = projectionSource(data, manifest, test, game, ply, chosen);
  if (!source) return null;
  const { model, side } = source;
  const hashes = manifest.sha256;
  const path = "models/" + model;
  if (
    !verified(path, hashes[side]) ||
    !verified(path + ".pred", hashes[side + "_pred"])
  )
    return null;
  const additive = hashes[side + "_add"];
  if (
    additive
      ? !verified(path + ".add", additive)
      : lstatSync(path + ".add", { throwIfNoEntry: false })
  )
    return null;
  const stamp = file(engine, 64 * 1024 * 1024).mtimeMs;
  const id = JSON.stringify([
    key,
    ply,
    model,
    source.fen,
    source.horizon,
    source.forecast,
    source.candidate,
    source.deltaCp,
    stamp,
    hashes[side],
    hashes[side + "_pred"],
    additive,
  ]);
  if (cache.has(id)) return cache.get(id);
  if (inFlight.has(id)) return inFlight.get(id);
  if (inFlight.size >= 4) return null;
  const task = project(source);
  inFlight.set(id, task);
  try {
    const result = await task;
    if (result) {
      if (cache.size >= 256) cache.delete(cache.keys().next().value);
      cache.set(id, result);
    }
    return result;
  } finally {
    inFlight.delete(id);
  }
}

export async function projectionEndpoint(req, res) {
  const { host, origin } = req.headers;
  const { localPort, remoteAddress } = req.socket;
  const parts = ids.exec(req.url);
  if (req.method !== "GET") res.statusCode = 405;
  else if (
    !["127.0.0.1", "::1", "::ffff:127.0.0.1"].includes(remoteAddress) ||
    !["127.0.0.1:" + localPort, "localhost:" + localPort].includes(host) ||
    (origin && origin !== "http://" + host) ||
    req.headers["sec-fetch-site"] === "cross-site"
  )
    res.statusCode = 403;
  else if (!parts) res.statusCode = 400;
  else {
    try {
      const value = await lookup(...parts.slice(1, 4).map(Number), !!parts[4]);
      return res.end(JSON.stringify(value));
    } catch {
      // Old replays, unmatched manifests and replaced model files have no verified projection.
    }
  }
  res.end("null");
}
