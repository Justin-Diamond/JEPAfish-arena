import { DatabaseSync } from "node:sqlite";
import {
  existsSync,
  lstatSync,
  readdirSync,
  readFileSync,
  statSync,
} from "node:fs";
import { execFile, spawn } from "node:child_process";
import { projectionEndpoint } from "./projection-server.js";
import field from "./bench/field.json" with { type: "json" };

const replayRoot = "runs/replays";
const replayName = /^(\d+)-(\d+)\.json$/;
const summaries = new Map();

// Only completed games are published in this directory. Keep compact headers
// in memory so a refresh does not decode thousands of per-ply reports.
function replaySummary(file) {
  const [, testId, gameNumber] = replayName.exec(file);
  const path = replayRoot + "/" + file;
  const { mtimeMs, size } = statSync(path);
  const cached = summaries.get(file);
  if (cached?.mtimeMs === mtimeMs && cached.size === size)
    return cached.summary;
  const { pgn } = JSON.parse(readFileSync(path, "utf8").replace(/^\uFEFF/, ""));
  const tags = Object.fromEntries(
    [
      ...pgn.matchAll(/^\[(White|Black|Opening|Event|Result) "(.+)"\]\s*$/gm),
    ].map(([, key, value]) => [key, value]),
  );
  const summary = {
    id: testId + "-" + gameNumber,
    testId: +testId,
    gameNumber: +gameNumber,
    names: [tags.White || "White", tags.Black || "Black"],
    result: tags.Result || "*",
    opening: tags.Opening || tags.Event || "OpenBench",
  };
  summaries.set(file, { mtimeMs, size, summary });
  return summary;
}

function player(label, model = "jepa", mode = "plain") {
  const path = "models/" + model + ".nnue";
  const files = [path];
  if (["structural", "structural-only", "residual", "concepts"].includes(model))
    files.push(path + ".add");
  if (
    [
      "ordering",
      "adaptive",
      "surprise",
      "full",
      "latent",
      "guided",
      "foresight",
    ].includes(mode)
  )
    files.push(path + ".pred");
  return { label, path, mode, files };
}
function external(label, path, options = []) {
  return { label, path, mode: "external", files: [path], options };
}
const baseline = player("Baseline NNUE", "baseline");
const residual = player("Residual JEPA", "residual");
const handcrafted = player("JEPA + handcrafted", "refined", "heuristic");
const arena = player("HQ tuned", "arena", "tuned");
// Lab manifests keep separate labels from expanded.py's official entries.
const current = player("JEPAfish v1", "JEPAfish-v1", "foresight");
const control = player("Benchmark NNUE (lab)", "million-baseline", "tuned");
const earlier = player("HQ flex6 foresight", "flex6", "foresight");
const presets = new Map([
  [
    "flex6-guided",
    [
      player("HQ flex6 guided", "flex6", "guided"),
      player("HQ guided", "arena", "guided"),
    ],
  ],
  [
    "flex6-foresight",
    [
      player("HQ flex6 foresight", "flex6", "foresight"),
      player("HQ foresight", "arena", "foresight"),
    ],
  ],
  [
    "flex6-control-guided",
    [
      player("HQ flex6 guided", "flex6", "guided"),
      player("HQ fixed6 guided", "fixed6", "guided"),
    ],
  ],
  [
    "flex6-control-foresight",
    [
      player("HQ flex6 foresight", "flex6", "foresight"),
      player("HQ fixed6 foresight", "fixed6", "foresight"),
    ],
  ],
  ["benchmark", [current, control]],
  ["arena", [arena, handcrafted]],
  ["guided", [player("HQ guided", "arena", "guided"), arena]],
  ["foresight", [player("HQ foresight", "arena", "foresight"), arena]],
  ["control", [arena, player("HQ supervised", "hq-baseline", "tuned")]],
  [
    "tinypawn",
    [arena, external("TinyPawn David", ".rivals/tinypawn-v1/david.exe")],
  ],
  [
    "stockfish",
    [
      arena,
      external(
        "Stockfish 19 (1900)",
        ".rivals/stockfish-sf_19/stockfish-windows-x86-64-universal.exe",
        ["UCI_LimitStrength=true", "UCI_Elo=1900"],
      ),
    ],
  ],
  ["hq", [player("HQ Heuristic JEPA", "hq-jepa", "heuristic"), handcrafted]],
  ["structural", [player("Structural JEPA", "structural"), residual]],
  [
    "structural-only",
    [
      player("Structural only", "structural-only"),
      player("Concepts only", "concepts"),
    ],
  ],
  ["residual", [residual, handcrafted]],
  [
    "structural-trained",
    [
      player("Structural + handcrafted", "structural-jepa", "heuristic"),
      handcrafted,
    ],
  ],
  ["plain", [player("JEPA NNUE"), baseline]],
  [
    "matched",
    [handcrafted, player("Baseline + handcrafted", "baseline", "heuristic")],
  ],
  [
    "multiblend",
    [
      player("Multi + handcrafted", "multi", "heuristic"),
      player("JEPA + handcrafted", "jepa", "heuristic"),
    ],
  ],
  ["heuristic", [player("JEPA Heuristic", "jepa", "heuristic"), baseline]],
  ["ordering", [player("JEPA Ordering", "jepa", "ordering"), baseline]],
  ["adaptive", [player("JEPA Adaptive", "jepa", "adaptive"), baseline]],
  ["surprise", [player("JEPA Surprise", "jepa", "surprise"), baseline]],
  ["full", [player("JEPA Full", "jepa", "full"), baseline]],
  ["refined", [player("Refined ordering", "refined", "ordering"), baseline]],
  ["joint", [player("Future concepts", "joint"), baseline]],
  ["frozen", [player("Frozen JEPA", "unsup"), baseline]],
  [
    "latent",
    [
      player("Latent only", "unsup", "latent"),
      player("JEPA one ply", "jepa", "searchless"),
    ],
  ],
  [
    "one-ply",
    [
      player("One ply", "jepa", "searchless"),
      player("Baseline one ply", "baseline", "searchless"),
    ],
  ],
  ["multi", [player("Multi-horizon", "multi"), baseline]],
  ["flex6-v-tuned", [earlier, arena]],
  ["flex6-v-guided", [earlier, player("HQ flex6 guided", "flex6", "guided")]],
  [
    "flex6-v-baseline",
    [earlier, player("HQ supervised", "hq-baseline", "tuned")],
  ],
  [
    "flex6-v-sf2300",
    [
      earlier,
      external("Stockfish 19 (2300)", ".rivals/" + field["Stockfish 19"].exe, [
        "UCI_LimitStrength=true",
        "UCI_Elo=2300",
      ]),
    ],
  ],
  ...Object.entries(field).map(([name, config]) => [
    "field-" + name.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
    [
      current,
      {
        ...external(name, ".rivals/" + config.exe, config.options),
        files: config.files.map((f) => ".rivals/" + f),
      },
    ],
  ]),
]);
function localFile(path) {
  try {
    return lstatSync(path).isFile();
  } catch {
    return false;
  }
}
export function availablePresets(exists = localFile) {
  return [...presets]
    .filter(([, pair]) =>
      pair.every((p) => p.files.every((path) => exists(path))),
    )
    .map(([key, [dev, base]]) => [
      key,
      dev.label,
      base.label,
      base.mode === "searchless",
    ]);
}
const moveTimes = [650, 2000, 5000, 10000];
const defaultMoveTime = 2000;
export function matchArgs(key, moveTime = defaultMoveTime) {
  if (!presets.has(key)) throw Error("Unknown match preset");
  if (!moveTimes.includes(moveTime)) throw Error("Invalid move time");
  const [dev, base] = presets.get(key);
  return [
    "-u",
    "bench/run.py",
    "--movetime",
    String(moveTime),
    "--games",
    "2",
    "--seed",
    String(1 + Math.floor(Math.random() * 2147483646)),
    "--dev-label",
    dev.label,
    "--dev-model",
    dev.path,
    "--dev-mode",
    dev.mode,
    "--base-label",
    base.label,
    ...(base.mode === "external"
      ? [
          "--base-engine",
          base.path,
          ...base.options.flatMap((option) => ["--base-option", option]),
        ]
      : ["--base-model", base.path, "--base-mode", base.mode]),
  ];
}
let worker = null;
let watch = { phase: "idle" };
const python = ".venv/Scripts/python.exe";
const required = [
  python,
  "bench/run.py",
  "bench/openings.txt",
  ".openbench/db.sqlite3",
  "engine/jepa.exe",
];

function feedBusy() {
  if (worker) return true;
  try {
    // The worker locks byte 0 on Windows. Its lock file persists between tests.
    readFileSync("runs/feed.lock");
  } catch (err) {
    if (err.code !== "ENOENT") return true;
  }
  try {
    const pid = Number(readFileSync("runs/feed.pid", "utf8"));
    if (!Number.isSafeInteger(pid) || pid < 1) return true;
    process.kill(pid, 0); // probe only
    return true;
  } catch (err) {
    return !["ENOENT", "ESRCH"].includes(err.code);
  }
}
function watchStatus() {
  const modes = availablePresets();
  const missingModel = [...current.files, ...control.files].find(
    (path) => !localFile(path),
  );
  const missing =
    required.find((path) => !existsSync(path)) ||
    (!modes.length ? "trained models" : undefined);
  return {
    ...watch,
    busy: feedBusy(),
    missing,
    missingModel,
    modes,
    moveTimes,
    defaultMoveTime,
  };
}
function runWatch(mode, moveTime) {
  const args = matchArgs(mode, moveTime);
  const child = spawn(python, args, {
    windowsHide: true,
    shell: false,
    env: {
      ...process.env,
      OMP_NUM_THREADS: "1",
      OPENBLAS_NUM_THREADS: "1",
      MKL_NUM_THREADS: "1",
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  worker = child;
  watch = { phase: "starting", mode, moveTime, completed: 0 };
  let output = "",
    error = "";
  child.stdout.setEncoding("utf8");
  child.stdout.on("data", (chunk) => {
    output = (output + chunk).slice(-4096);
    const id = output.match(
      /OpenBench http:\/\/127\.0\.0\.1:8007\/test\/(\d+)\//,
    );
    if (id) {
      watch.testId = Number(id[1]);
      watch.phase = "playing";
    }
    const games = [...output.matchAll(/^#\d+ game (\d+):/gm)];
    if (games.length) watch.completed = Number(games.at(-1)[1]);
  });
  child.stderr.setEncoding("utf8");
  child.stderr.on("data", (chunk) => {
    error = (error + chunk).slice(-4096);
  });
  child.on("error", (err) => {
    error = err.message;
  });
  child.on("close", (code) => {
    worker = null;
    if (code === 0) {
      watch.phase = "finished";
      return;
    }
    watch.phase = "error";
    console.error("Watch match failed", error);
    watch.problem = /already running/i.test(error)
      ? "Another worker is using the game feed."
      : /ConnectionError|Connection refused|10061/.test(error)
        ? "OpenBench is not responding on port 8007."
        : "The match worker stopped before completion. Check the dashboard server log.";
  });
}
function watchEndpoint(req, res) {
  const send = (status, data) => {
    res.statusCode = status;
    res.end(JSON.stringify(data));
  };
  if (req.method === "GET" && req.url === "/") return send(200, watchStatus());
  if (req.method !== "POST") return send(405, { problem: "POST required." });
  // Require a loopback socket, exact dev server origin and a custom header.
  // Select only a fixed preset and move time, never paths or raw arguments.
  const host = req.headers.host;
  if (
    req.socket.localPort !== 5180 ||
    !["127.0.0.1", "::1", "::ffff:127.0.0.1"].includes(
      req.socket.remoteAddress,
    ) ||
    !["127.0.0.1:5180", "localhost:5180"].includes(host) ||
    req.headers.origin !== "http://" + host ||
    req.headers["x-jepa-watch"] !== "1"
  )
    return send(403, {
      problem: "Start the match from the local dashboard on port 5180.",
    });
  const [mode, duration, ...extra] = req.url.slice(1).split("/");
  if (!presets.has(mode)) return send(400, { problem: "Unknown match mode." });
  const moveTime =
    duration === undefined
      ? defaultMoveTime
      : moveTimes.find((ms) => String(ms) === duration);
  if (extra.length || moveTime === undefined)
    return send(400, { problem: "Choose one of the listed move times." });
  const state = watchStatus();
  if (state.busy)
    return send(409, { problem: "Another worker is using the game feed." });
  if (state.missing || !state.modes.some(([key]) => key === mode))
    return send(503, {
      problem:
        "Missing " +
        (state.missing || "engine or model files for the selected preset"),
    });
  runWatch(mode, moveTime);
  return send(202, watchStatus());
}
function bridge(server) {
  // The growing replay archive is excluded from HMR. Serve only published
  // numeric batches and the two indexes, including files created after startup.
  server.middlewares.use("/arena384", (req,res,next)=>{
    const name=new URL(req.url,"http://localhost").pathname.slice(1);
    if (!/^(?:(?:field|standings|profiles|legacy)\.json|(?:index|pilots|calibrations|reference|\d+-\d+)\.bin)$/.test(name)) return next();
    try {
      const content=readFileSync("public/arena384/"+name);
      res.setHeader("Cache-Control","no-store");
      res.setHeader("Content-Type",name.endsWith(".json")?"application/json":"application/octet-stream");
      res.end(content);
    } catch {
      res.statusCode=404;
      res.end("Archive unavailable");
    }
  });
  server.middlewares.use("/api", (_, res, next) => {
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.setHeader("Cache-Control", "no-store");
    next();
  });
  server.middlewares.use("/api/watch", watchEndpoint);
  server.middlewares.use("/api/projection", projectionEndpoint);
  server.middlewares.use("/api/replays", (req, res) => {
    const url = new URL(req.url, "http://localhost");
    if (url.pathname !== "/") {
      const file = url.pathname.slice(1) + ".json";
      if (replayName.test(file)) {
        const path = replayRoot + "/" + file;
        try {
          if (lstatSync(path).isFile())
            return res.end(readFileSync(path, "utf8").replace(/^\uFEFF/, ""));
        } catch {
          /* A file can disappear between listing and playback. */
        }
      }
      res.statusCode = 404;
      return res.end("null");
    }
    const filter = url.searchParams.get("test");
    const offset = Math.max(
      0,
      Math.floor(Number(url.searchParams.get("offset")) || 0),
    );
    let files;
    try {
      files = readdirSync(replayRoot, { withFileTypes: true })
        .filter(
          (f) =>
            f.isFile() &&
            replayName.test(f.name) &&
            (!filter || f.name.startsWith(filter + "-")),
        )
        .map((f) => f.name)
        .sort((a, b) => b.localeCompare(a, "en", { numeric: true }));
    } catch (err) {
      if (err.code !== "ENOENT") {
        res.statusCode = 503;
        return res.end("null");
      }
      files = [];
    }
    const rows = [];
    for (const file of files.slice(offset, offset + 30)) {
      try {
        rows.push(replaySummary(file));
      } catch {
        /* Skip partial writes until the next refresh. */
      }
    }
    res.end(JSON.stringify({ total: files.length, rows }));
  });
  server.middlewares.use("/api/archive", (req, res) => {
    const id = req.url.match(/^\/(\d+)$/)?.[1];
    if (!id) return res.end("[]");
    execFile(
      ".venv/Scripts/python.exe",
      ["archive.py", id],
      { windowsHide: true, timeout: 15000, maxBuffer: 8e6 },
      (err, out) => res.end(err ? "[]" : out),
    );
  });
  server.middlewares.use("/api/tests", (_, res) => {
    let db;
    try {
      db = new DatabaseSync(".openbench/db.sqlite3", { readOnly: true });
      const tests = db
        .prepare(
          `SELECT t.id, d.name dev,b.name base,dev_netname,base_netname,dev_options,base_options,
            dev_time_control tc,base_time_control btc,test_mode,games,wins,draws,losses,finished,
            max_games, LL,LD,DD,DW,WW,approved,error,book_name, info
            FROM OpenBench_test t JOIN OpenBench_engine d ON t.dev_id=d.id
            JOIN OpenBench_engine b ON t.base_id=b.id WHERE deleted=0 ORDER BY t.id DESC`,
        )
        .all();
      res.end(JSON.stringify(tests));
    } catch {
      res.statusCode = 503;
      res.end("null");
    } finally {
      db?.close();
    }
  });
  server.middlewares.use("/api/feed", (req, res) => {
    try {
      const { mtimeMs, size } = statSync("feed.json");
      const tag = '"' + mtimeMs + "-" + size + '"';
      res.setHeader("ETag", tag);
      res.setHeader("X-Feed-Updated", String(mtimeMs));
      if (req.headers["if-none-match"] === tag) {
        res.statusCode = 304;
        return res.end();
      }
      res.end(readFileSync("feed.json", "utf8").replace(/^\uFEFF/, ""));
    } catch {
      res.end("null");
    }
  });
}
export default {
  base: "./",
  server: {
    host: "127.0.0.1",
    port: 5180,
    strictPort: true,
    fs: { deny: [".env*", "**/.git/**", "**/.openbench/**", "**/.venv/**"] },
    watch: {
      ignored: [
        "**/.openbench/**",
        "**/.venv/**",
        "**/feed.json*",
        "**/runs/**",
        "**/public/arena384/**",
        "**/data/**",
        "**/models/**",
      ],
    },
  },
  plugins: [
    {
      name: "local-data",
      configureServer: bridge,
      configurePreviewServer: bridge,
    },
  ],
};
