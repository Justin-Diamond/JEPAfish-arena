"""Stage the portable, static JEPAfish Arena in tmp/arena-template.

Run from a complete checkout after refreshing the public paper and archives.
The output is disposable. No Git, cloud SDK, credentials or lab server needed.
"""

import json
from pathlib import Path
import re
import shutil


ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "tmp" / "arena-template"
README = Path(__file__).with_name("arena_template.md")

# Keep this list explicit. The research checkout also contains local service
# code, private configuration, raw trials and many unrelated generated files.
CLIENT = """
LICENSE index.html package-lock.json
AnalysisControls.jsx ArenaLeaderboard.jsx ArenaPanels.jsx ConceptComparison.jsx
EngineDiagram.jsx EngineProfile.jsx EvaluationBar.jsx FeatureGrid.jsx FourLeaderboard.jsx
GameExport.jsx GameFeatures.jsx Home.jsx Lookahead.jsx MatchEvaluation.jsx OpponentPicker.jsx
Play.jsx PositionEval.jsx PositionInsight.jsx ReplayBar.jsx ReviewLayout.jsx RuleHeatmap.jsx
SearchForecast.jsx Welcome.jsx WindowStudy.jsx main.jsx
active384.js badges.js browser-engines.js dozen.js engine-profiles.js four-leaderboard.js
game-export.js games.js insight.js match-view.js match-weights.js official.js play-game.js
preview.js replay-archive.js review-layout.js rule-score.js search-forecast.js search-score.js
share-game.js training-games.js
arena-names.json arena-summary.json best-games.json championship.json home-copy.json
home-example.json home-puzzle.json window-examples.json calibration/index.json supplement/index.json
arena-progress.css concept-comparison.css engine-diagram.css engine-profile.css
evaluation-bar.css evaluation-history.css four-leaderboard.css game-explorer.css
game-export.css game-features.css home.css leaderboard.css match-evaluation.css
play.css position-eval.css position-insight.css replay.css review-layout.css
rule-heatmap.css search-forecast.css style.css welcome.css window-study.css
""".split()

ASSETS = """
arena-study.png arena-neuron.png Championship.xlsx contact.css jepafish-320.webp jepafish-icon.png
jepafish-paper.png jepafish.png jepafish-white.png JEPAfish-Engine-Source.zip JEPAfish-OpenBench-PGN.zip
JEPAfish-Study.docx JEPAfish-Study.html JEPAfish-Study.pdf
JEPAfish-Windows-x64.sha256 JEPAfish-Windows-x64.zip site-nav-inter-LICENSE.txt
site-nav-inter.woff2 site-nav-lucide-LICENSE.txt site-nav.css study384.css
""".split()

ARCHIVES = {
    "public/arena384": "field.json index.bin pilots.bin calibrations.bin reference.bin",
    "official": "index.bin games.bin benchmark.bin examples.bin historic.bin",
    "calibration": "forecast.bin games.bin",
    "supplement": "games.bin",
}

# These directories contain the browser engines and their required source,
# notices and documentation. Only the public release file types are copied.
PUBLIC_DIRS = {
    "engine": {".wasm", ".nnue", ".pred", ".txt", ".js"},
    "logos": {".png", ".svg", ".gif", ".md"},
    "study-data": {".csv", ".json", ".svg", ".md"},
    "opponents": {".js", ".mjs", ".wasm", ".bin", ".nnue", ".html", ".txt",
                  ".tgz", ".c", ".h", ".py"},
}

VITE_CONFIG = """import {readFileSync} from "node:fs";

// Relative asset URLs work at the root or inside a GitHub Pages subfolder.
export default {
  base: "./",
  plugins: [{
    name: "arena-notices",
    apply: "build",
    generateBundle() {
      const packages = [
        "react", "react-dom", "react-chessboard", "chess.js", "@fontsource-variable/inter",
        "lucide-react", "scheduler", "@dnd-kit/core", "@dnd-kit/accessibility",
        "@dnd-kit/utilities", "tslib",
      ];
      const notices = packages.map(name => {
        const license = name === "tslib" ? "LICENSE.txt" : "LICENSE";
        return name + "\\n\\n" + readFileSync("node_modules/" + name + "/" + license, "utf8");
      });
      this.emitFile({type:"asset", fileName:"NOTICES.txt", source:notices.join("\\n\\n")});
      this.emitFile({type:"asset", fileName:"LICENSE", source:readFileSync("LICENSE")});
      this.emitFile({type:"asset", fileName:".nojekyll", source:""});
    },
  }],
};
"""


def copy(src, dst=None):
    path = ROOT / src
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f"Expected a regular release file: {src}")
    output = STAGE / (dst or src)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, output)


def write(name, text):
    (STAGE / name).write_text(text, encoding="utf-8", newline="\n")


def strip_block(text, start, end, replacement=""):
    """Remove the lab branch, failing visibly if the source layout has changed."""
    if text.count(start) != 1:
        raise ValueError(f"Recheck template extraction at {start!r}")
    left = text.index(start)
    right = text.index(end, left + len(start))
    return text[:left] + replacement + text[right:]


def static_app():
    # Keep the same public React app, including local PGN imports and Watch,
    # without the lab feed, OpenBench launcher or server-side replay paths.
    source = (STAGE / "main.jsx").read_text(encoding="utf-8")
    for start, end in [
        ("function Bench(", "function BestGames("),
        ("function useMatchLauncher(", "function App("),
        ("  const showLauncher =", "  function filterGames("),
        ("  async function load(id)", "  async function upload("),
        ('      {tab === "Arena" && !setup && launcher.problem', "      {replayError &&"),
        ("              {!official && (", "            </>"),
        ('      ) : tab === "Arena" && waiting ? (', '      ) : tab === "Arena" ? ('),
    ]:
        source = strip_block(source, start, end)
    source = strip_block(source, "          <Bench\n", "        </>",
                         "          <OfficialBench tests={tests} />\n")
    source = strip_block(source, "      <ArenaHeader page={tab}", "      {replayError &&",
                         "      <ArenaHeader page={tab} navigate={navigate} />\n")
    source = source.replace("  estimate,\n", "").replace("    [setup, setSetup] = state(false),\n", "")
    source = source.replace("    setSetup(false);\n", "").replace("!waiting && (!official || selected)", "selected")
    source = source.replace("const { live, status } = useFeed();", "const live = null;")
    source = source.replace("      {showLauncher && <MatchLauncher {...launcher} view={() => open(null)} />}\n", "")
    write("main.jsx", source)

    source = (STAGE / "official.js").read_text(encoding="utf-8")
    source = strip_block(source, "export const official =", "const direct =", "export const official = true;\n")
    source = source.replace('  if (!official) return (await fetch("/api/tests")).json();\n', "")
    source = strip_block(source, "  if (!official)\n", "  if (isCalibration(test))")
    source = strip_block(source, "  if (!official) {\n    const res =", "  let item, entry;")
    source = strip_block(source, "  if (!official) {\n    const response =", "  const [, , , test, game, ...parts]")
    write("official.js", source)
    path = STAGE / "Lookahead.jsx"
    write(path.name, path.read_text(encoding="utf-8").replace('"/api/projection/"', '"/archive/projection/"'))

    source = (STAGE / "ArenaLeaderboard.jsx").read_text(encoding="utf-8")
    source = strip_block(source, "  const [profiles,", "  const [status,")
    source = source.replace("showExperiments={!props.official}", "showExperiments={false}")
    write("ArenaLeaderboard.jsx", source.replace("        profiles={profiles}\n        legacy={legacy}\n", ""))

    # A copied site never contacts the original signup or analytics service.
    source = (STAGE / "Home.jsx").read_text(encoding="utf-8")
    source = source.replace("useEffect, useRef, useState", "useEffect, useState")
    source = source.replace('import CommunitySignup, { CommunityLink } from "./CommunitySignup";\n', "")
    source = source.replace("  const signup = useRef(null);\n", "")
    source = source.replace("<ArenaHeader><CommunityLink dialog={signup}/></ArenaHeader>", "<ArenaHeader/>")
    write("Home.jsx", source.replace("      <CommunitySignup dialog={signup}/>\n", ""))
    home = (STAGE / "home.css").read_text(encoding="utf-8")
    links = (ROOT / "community-signup.css").read_text(encoding="utf-8").split(".home .arena-header", 1)[0]
    write("home.css", home + "\n" + links + ".home-quick-links+.home-facts {margin-top:16px}\n")


def stage():
    if STAGE.resolve() != STAGE or (STAGE / ".git").exists():
        raise ValueError("Staging needs a real, disposable folder outside any nested Git checkout.")
    if STAGE.exists():
        marker = STAGE / "README.md"
        if not marker.is_file() or not marker.read_text(encoding="utf-8").startswith("# JEPAfish Arena template"):
            raise ValueError(f"Refusing to replace an unrecognized folder: {STAGE}")
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    write("README.md", README.read_text(encoding="utf-8"))
    write(".gitignore", "node_modules/\ndist/\n*.log\n.env*\n")
    for name in CLIENT:
        copy(name)
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    manifest = {key: package[key] for key in ("name", "version", "type", "author", "license", "dependencies")}
    manifest.update(private=True, scripts={"dev": "vite", "build": "vite build", "preview": "vite preview"})
    write("package.json", json.dumps(manifest, indent=2) + "\n")
    write("vite.config.js", VITE_CONFIG)
    static_app()
    for name in ASSETS:
        copy("public/" + name)
    for directory, suffixes in PUBLIC_DIRS.items():
        for path in sorted((ROOT / "public" / directory).rglob("*")):
            if path.suffix in suffixes and path.is_file():
                copy(path.relative_to(ROOT))
    for directory, indexes in ARCHIVES.items():
        for filename in indexes.split():
            copy(Path(directory) / filename, Path("public") / Path(directory).name / filename)
        for path in sorted((ROOT / directory).glob("*.bin")):
            if re.fullmatch(r"[0-9]+-[0-9]+\.bin", path.name):
                copy(path.relative_to(ROOT), Path("public") / path.parent.name / path.name)

    files = [file for file in STAGE.rglob("*") if file.is_file()]
    for path in files:
        if path.suffix in {".html", ".js", ".jsx", ".json", ".mjs"}:
            data = path.read_bytes()
            if any(token in data for token in (b".lambda-url.", b"/api/", b"communityEndpoint",
                    b"ADMIN_DIGEST", b"CommunitySignup", b"127.0.0.1:8007")):
                raise ValueError(f"Unexpected service reference: {path}")
    print(f"Staged {len(files):,} files, {sum(p.stat().st_size for p in files):,} bytes in {STAGE}")


if __name__ == "__main__":
    stage()
